import 'dart:async';
import 'dart:convert';

import 'package:collection/collection.dart';
import 'package:flutter/material.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';
import 'package:permission_handler/permission_handler.dart';

import 'protocol.dart';
import 'storage.dart';

class BleManager extends ChangeNotifier {
  final StorageRepo storage;

  List<ScanResult> scanResults = [];
  bool scanning = false;
  bool autoConnecting = false;
  bool connecting = false;
  bool connected = false;
  String statusText = "대기 중";
  bool showScanResults = false;

  BluetoothDevice? _device;
  BluetoothCharacteristic? _rxChar;
  BluetoothCharacteristic? _txChar;

  StreamSubscription<List<ScanResult>>? _scanSub;
  StreamSubscription<BluetoothConnectionState>? _connSub;
  StreamSubscription<List<int>>? _notifySub;
  Timer? _statusPollTimer;
  DateTime? _lastScanStart;
  DateTime? _lastRxTime;
  Duration _linkTimeout = const Duration(seconds: 24);
  int _consecutiveTxFail = 0;
  final int _maxTxFail = 2;
  final int _minRssiForAutoConnect = -80; // dBm 이하일 경우 건너뜀
  final Duration _minAutoScanInterval = const Duration(seconds: 6);
  final Duration _minManualScanInterval = const Duration(seconds: 30);

  List<RememberedDevice> savedDevices = [];
  RememberedDevice? selectedDevice;

  String addrHex = "FFFFFFFF";
  final String writeUuid =
      uuidTxFallbacks.first; // 하드코딩: 기본 Write FFF2, 내부 fallback만 사용
  bool useExtendedCfg = false;
  double holdSecs = 2.0;
  double holdHz = 5.0;
  bool autoLowerEnabled = true;
  bool autoLowerSuspended = false;
  Duration statusPollInterval = const Duration(seconds: 5);

  ExtStatus? lastStatus;
  String lastStatusLine = "";
  DateTime? get lastRxTime => _lastRxTime;

  bool _autoScanLoopEnabled = false;
  bool _autoScanScheduled = false;

  BleManager({required this.storage});

  bool get hasRemembered => savedDevices.isNotEmpty;
  bool get hasSelected => selectedDevice != null;

  Future<void> init() async {
    savedDevices = await storage.loadDevices();
    final targetMac = storage.loadSelectedMac();
    if (targetMac != null) {
      selectedDevice = savedDevices.firstWhereOrNull(
        (d) => d.deviceMac == targetMac,
      );
    }
    selectedDevice ??= savedDevices.firstOrNull;
    if (selectedDevice != null) {
      _applyDevice(selectedDevice!);
    }
    notifyListeners();
  }

  Future<void> ensurePermissions() async {
    final requests = <Permission>[
      Permission.bluetooth,
      Permission.bluetoothScan,
      Permission.bluetoothConnect,
      // Android 11 이하 스캔 대응용
      Permission.location,
    ];
    for (final p in requests) {
      if (!await p.isGranted) {
        await p.request();
      }
    }
    // 위치 서비스가 OFF일 경우 일부 단말에서 스캔 불가 → 안내
    if (!await Permission.location.serviceStatus.isEnabled) {
      statusText = "위치 서비스 OFF: 스캔이 제한될 수 있습니다.";
      notifyListeners();
    }
  }

  void _applyDevice(RememberedDevice d) {
    addrHex = d.addrHex;
    useExtendedCfg = d.useExtendedCfg;
    holdSecs = d.holdSecs;
    holdHz = d.holdHz;
    autoLowerEnabled = d.autoLowerEnabled;
    statusPollInterval = Duration(seconds: d.statusPollSec.toInt());
    statusText = "선택: ${d.deviceMac ?? d.deviceName ?? ''}";
    notifyListeners();
  }

  Future<void> startScan({
    bool autoConnect = false,
    bool forManualAdd = false,
  }) async {
    if (scanning) return;
    _autoScanLoopEnabled = autoConnect && hasSelected;
    if (autoConnect && !hasSelected) return;
    showScanResults = forManualAdd;
    final minInterval = autoConnect
        ? _minAutoScanInterval
        : _minManualScanInterval;
    final now = DateTime.now();
    if (_lastScanStart != null &&
        now.difference(_lastScanStart!) < minInterval) {
      final wait = minInterval - now.difference(_lastScanStart!);
      statusText = "스캔 대기중...(${wait.inSeconds}s)";
      notifyListeners();
      await Future.delayed(wait);
    }
    _lastScanStart = DateTime.now();
    final adapterOn = await FlutterBluePlus.adapterState.firstWhere(
      (s) => true,
      orElse: () => BluetoothAdapterState.unknown,
    );
    if (adapterOn != BluetoothAdapterState.on) {
      statusText = "블루투스가 꺼져 있습니다.";
      notifyListeners();
      return;
    }
    scanResults = [];
    scanning = true;
    autoConnecting = autoConnect;
    statusText = autoConnect ? "자동 연결 시도" : "스캔 중";
    notifyListeners();

    await _scanSub?.cancel();
    _scanSub = FlutterBluePlus.scanResults.listen((results) async {
      scanResults = results;
      notifyListeners();
      if (autoConnect && hasSelected) {
        final match = results.firstWhereOrNull(_matchSelected);
        if (match != null) {
          if (match.rssi < _minRssiForAutoConnect) {
            statusText = "신호 약함(RSSI ${match.rssi}dBm): 가까이 이동 후 연결 시도";
            notifyListeners();
            return;
          }
          await connectTo(match.device);
        }
      }
    });

    try {
      await FlutterBluePlus.startScan(timeout: const Duration(seconds: 8));
    } catch (e) {
      scanning = false;
      autoConnecting = false;
      statusText = "스캔 제한: 잠시 후 재시도";
      notifyListeners();
      _scheduleAutoScan(
        delay: autoConnect ? _minAutoScanInterval : _minManualScanInterval,
      );
      return;
    }
    scanning = false;
    if (autoConnect && !connected) {
      autoConnecting = true; // 계속 자동 연결 대기 상태 유지
      statusText = scanResults.isEmpty
          ? "자동 연결 대기: 저장된 기기 탐색 중"
          : "자동 연결 대기: 후보 발견됨";
    } else {
      autoConnecting = false;
      statusText = scanResults.isEmpty ? "주변 장치 없음" : "스캔 완료";
    }
    notifyListeners();
    if (_autoScanLoopEnabled && hasSelected && !connected) {
      _scheduleAutoScan();
    }
  }

  bool _matchSelected(ScanResult r) {
    if (selectedDevice == null) return false;
    final mac = r.device.remoteId.str.toLowerCase();
    final advName = r.advertisementData.advName;
    final name = (advName.isNotEmpty ? advName : r.device.platformName)
        .toLowerCase();
    final targetMac = selectedDevice!.deviceMac?.toLowerCase();
    final targetName = selectedDevice!.deviceName?.toLowerCase();
    if (targetMac != null && targetMac.isNotEmpty && mac == targetMac)
      return true;
    if (targetName != null && targetName.isNotEmpty && name == targetName)
      return true;
    return false;
  }

  Future<void> connectTo(BluetoothDevice device) async {
    if (connecting || connected) {
      await disconnect();
    }
    _autoScanLoopEnabled = false;
    _statusPollTimer?.cancel();
    await stopScan();
    connecting = true;
    statusText = "연결 중: ${device.platformName}";
    notifyListeners();
    _device = device;

    await _connSub?.cancel();
    _connSub = device.connectionState.listen((s) async {
      connected = s == BluetoothConnectionState.connected;
      notifyListeners();
      if (connected) {
        try {
          await _postConnect();
        } catch (e, st) {
          statusText = "연결 준비 실패: $e";
          notifyListeners();
          debugPrint("postConnect error: $e\n$st");
          await disconnect();
        }
      } else {
        statusText = "연결 끊김 - 자동 재연결 시도";
        notifyListeners();
        _cleanupConnection();
        await startScan(autoConnect: true, forManualAdd: false);
      }
    });

    await _device?.connect(autoConnect: false);
    // 연결 직후 RSSI가 약하면 곧바로 안내 후 재시도 유도
    try {
      final rssi = await _device?.readRssi() ?? 0;
      if (rssi < _minRssiForAutoConnect) {
        statusText = "신호 약함(RSSI ${rssi}dBm): 가까이 이동 후 다시 연결하세요.";
        await disconnect();
        await startScan(autoConnect: true);
        return;
      }
    } catch (_) {
      // 일부 플랫폼에서 readRssi 미지원
    }
  }

  Future<void> _postConnect() async {
    connecting = false;
    statusText = "서비스 검색 중…";
    notifyListeners();
    try {
      await _device?.requestMtu(185);
      await _device?.requestConnectionPriority(
        connectionPriorityRequest: ConnectionPriority.high,
      );
    } catch (_) {
      // 일부 플랫폼/버전에서만 지원
    }
    final services = await _device!.discoverServices();
    _rxChar = _findCharacteristic(services, uuidRx);
    _txChar =
        _findCharacteristic(services, writeUuid) ??
        _findCharacteristic(services, uuidTxFallbacks.last);
    if (_rxChar == null || _txChar == null) {
      _chooseFallbackChars(services);
    }
    if (_rxChar == null || _txChar == null) {
      _debugServices(services);
      statusText = "필수 특성을 찾을 수 없습니다.";
      notifyListeners();
      return;
    }
    await _notifySub?.cancel();
    await _rxChar!.setNotifyValue(true);
    _notifySub = _rxChar!.onValueReceived.listen(_onNotify);
    statusText = "연결됨: ${_device?.platformName}";
    _lastRxTime = DateTime.now();
    _consecutiveTxFail = 0;
    notifyListeners();

    // 초기 핸드셰이크: 첫 Notify/ACK가 없으면 재연결 유도
    Future.delayed(const Duration(seconds: 5), () async {
      if (!connected) return;
      if (_lastRxTime == null ||
          DateTime.now().difference(_lastRxTime!) >
              const Duration(seconds: 4)) {
        await _handleUnhealthy("수신 없음(초기 핸드셰이크 실패)");
      }
    });

    await queryStatus();
    await Future.delayed(const Duration(milliseconds: 600));
    await _triggerAutoLowerIfNeeded();
    _startStatusPolling();
  }

  void _onNotify(List<int> data) {
    _markRx();
    final text = ascii.decode(data, allowInvalid: true).trim();
    if (text.isEmpty) return;
    for (final line in text.split('\n').map((e) => e.trim())) {
      if (line.isEmpty) continue;
      final ack = parseAckLine(line);
      final st = decodeExtStatus(line);
      if (st != null) {
        lastStatus = st;
        lastStatusLine = describeExtStatus(st);
      }
      if (ack != null) {
        statusText = "ACK 수신: $ack";
      } else if (st != null) {
        statusText = "상태 수신: ${st.stateText}";
      } else {
        statusText = "수신: $line";
      }
    }
    notifyListeners();
  }

  Future<void> queryStatus() async {
    final ok = await _txCmd("0101");
    if (ok) _markRx(); // 응답이 없어도 TX 성공 시 링크를 살렸다고 간주
  }

  Future<void> sendUp() async {
    autoLowerSuspended = true;
    notifyListeners();
    await _sendHold("0234");
  }

  Future<void> sendDown({bool hold = false}) async {
    if (hold) {
      await _sendHold("0235");
    } else {
      await _txCmd("0235");
    }
  }

  Future<void> _triggerAutoLowerIfNeeded() async {
    if (autoLowerEnabled && !autoLowerSuspended) {
      await sendDown(hold: true);
    }
  }

  Future<void> _sendHold(String bodyHex) async {
    final intervalMs = (1000 / holdHz).clamp(50, 1000).toInt();
    final end = DateTime.now().add(
      Duration(milliseconds: (holdSecs * 1000).toInt()),
    );
    while (DateTime.now().isBefore(end) && connected) {
      final ok = await _txCmd(bodyHex);
      if (!ok) {
        if (_consecutiveTxFail >= _maxTxFail) return;
      }
      await Future.delayed(Duration(milliseconds: intervalMs));
    }
  }

  Future<bool> _txCmd(String bodyHex) async {
    if (_txChar == null) {
      statusText = "전송 실패: Write 특성을 찾지 못했습니다.";
      notifyListeners();
      return false;
    }
    final payload = buildPayload(addrHex, bodyHex);
    final bytes = utf8.encode(payload);
    try {
      await _txChar!.write(bytes, withoutResponse: false);
      statusText =
          "[TX] $bodyHex via ${_txChar!.uuid.toString().toLowerCase()}";
      _consecutiveTxFail = 0;
      _markRx(); // TX 성공 시에도 링크 활성으로 간주
      return true;
    } catch (e) {
      statusText = "전송 실패: $e";
      _consecutiveTxFail += 1;
      if (_consecutiveTxFail >= _maxTxFail) {
        await _handleUnhealthy("연속 전송 실패");
      }
      return false;
    }
    finally {
      notifyListeners();
    }
  }

  Future<void> disconnect() async {
    await _notifySub?.cancel();
    await _connSub?.cancel();
    _statusPollTimer?.cancel();
    if (_device != null) {
      await _device!.disconnect();
    }
    _cleanupConnection();
    statusText = "연결 종료";
    notifyListeners();
  }

  void _cleanupConnection() {
    _statusPollTimer?.cancel();
    connected = false;
    connecting = false;
    autoLowerSuspended = false;
    _autoScanLoopEnabled = hasSelected;
    _lastScanStart = null; // 바로 재스캔 가능하도록 초기화
    _lastRxTime = null;
    _consecutiveTxFail = 0;
    _rxChar = null;
    _txChar = null;
    _device = null;
    notifyListeners();
  }

  Future<void> stopScan() async {
    await _scanSub?.cancel();
    try {
      await FlutterBluePlus.stopScan();
    } catch (_) {
      // ignore
    }
    autoConnecting = false;
    scanning = false;
    scanResults = [];
    showScanResults = false;
    statusText = hasSelected ? "자동 연결 대기: 저장된 기기 탐색 중" : "대기 중";
    notifyListeners();
  }

  Future<void> clearRemembered() async {
    await storage.clearAllDevices();
    savedDevices = [];
    selectedDevice = null;
    autoLowerEnabled = true;
    autoLowerSuspended = false;
    _autoScanLoopEnabled = false;
    statusText = "저장된 장치 삭제";
    notifyListeners();
  }

  Future<void> saveSettings({
    String? newAddr,
    bool? newUseExt,
    double? newHoldSecs,
    double? newHoldHz,
    bool? newAutoLower,
    Duration? newStatusPollInterval,
  }) async {
    updateConfig(
      addr: newAddr,
      useExt: newUseExt,
      holdS: newHoldSecs,
      holdH: newHoldHz,
      autoLower: newAutoLower,
      pollInterval: newStatusPollInterval,
    );
    if (selectedDevice != null) {
      await addOrUpdateDevice(
        selectedDevice!.copyWith(
          addrHex: addrHex,
          useExtendedCfg: useExtendedCfg,
          holdSecs: holdSecs,
          holdHz: holdHz,
          autoLowerEnabled: autoLowerEnabled,
          statusPollSec: statusPollInterval.inSeconds.toDouble(),
        ),
        setSelected: true,
        persistSelection: true,
      );
    }
    statusText = "설정 저장 완료";
    notifyListeners();
  }

  void updateConfig({
    String? addr,
    bool? useExt,
    double? holdS,
    double? holdH,
    bool? autoLower,
    Duration? pollInterval,
  }) {
    if (addr != null) addrHex = addr;
    if (useExt != null) useExtendedCfg = useExt;
    if (holdS != null) holdSecs = holdS;
    if (holdH != null) holdHz = holdH;
    if (autoLower != null) autoLowerEnabled = autoLower;
    if (pollInterval != null) statusPollInterval = pollInterval;
    notifyListeners();
  }

  void _scheduleAutoScan({Duration? delay}) {
    if (_autoScanScheduled) return;
    _autoScanScheduled = true;
    Future.delayed(delay ?? _minAutoScanInterval, () async {
      _autoScanScheduled = false;
      if (!_autoScanLoopEnabled || connected || scanning == true) return;
      if (!hasSelected) return;
      await startScan(autoConnect: true);
    });
  }

  Future<void> addOrUpdateDevice(
    RememberedDevice d, {
    bool setSelected = false,
    bool persistSelection = false,
  }) async {
    final mac = d.deviceMac ?? "";
    final idx = savedDevices.indexWhere(
      (e) => mac.isNotEmpty && e.deviceMac?.toLowerCase() == mac.toLowerCase(),
    );
    if (idx >= 0) {
      savedDevices[idx] = d;
    } else {
      savedDevices.add(d);
    }
    if (setSelected) {
      selectedDevice = d;
      _applyDevice(d);
    }
    await storage.saveDevices(
      savedDevices,
      selectedMac: persistSelection
          ? (selectedDevice?.deviceMac ?? d.deviceMac ?? "")
          : null,
    );
    notifyListeners();
  }

  Future<void> selectDeviceByMac(String mac) async {
    final d = savedDevices.firstWhereOrNull(
      (e) => (e.deviceMac ?? "").toLowerCase() == mac.toLowerCase(),
    );
    if (d == null) return;
    selectedDevice = d;
    _applyDevice(d);
    await storage.saveDevices(savedDevices, selectedMac: mac);
    if (!connected && !connecting) {
      await startScan(autoConnect: true);
    }
  }

  Future<void> removeDevice(String mac) async {
    savedDevices.removeWhere(
      (e) => (e.deviceMac ?? "").toLowerCase() == mac.toLowerCase(),
    );
    if (selectedDevice != null &&
        (selectedDevice!.deviceMac ?? "").toLowerCase() == mac.toLowerCase()) {
      selectedDevice = savedDevices.firstOrNull;
      if (selectedDevice != null) {
        _applyDevice(selectedDevice!);
      }
    }
    await storage.saveDevices(
      savedDevices,
      selectedMac: selectedDevice?.deviceMac,
    );
    notifyListeners();
  }

  BluetoothCharacteristic? _findCharacteristic(
    List<BluetoothService> services,
    String targetUuid,
  ) {
    final target = targetUuid.toLowerCase();
    for (final s in services) {
      for (final c in s.characteristics) {
        if (c.uuid.toString().toLowerCase() == target) {
          return c;
        }
      }
    }
    for (final s in services) {
      for (final c in s.characteristics) {
        if (c.uuid.toString().toLowerCase().endsWith(target.substring(4))) {
          return c;
        }
      }
    }
    return null;
  }

  void _debugServices(List<BluetoothService> services) {
    debugPrint("[BLE] 발견된 서비스/특성:");
    for (final s in services) {
      final chars = s.characteristics
          .map((c) => c.uuid.toString().toLowerCase())
          .join(", ");
      debugPrint("  service ${s.uuid.toString().toLowerCase()} chars: $chars");
    }
  }

  void _chooseFallbackChars(List<BluetoothService> services) {
    // Notify 후보
    _rxChar ??= services
        .expand((s) => s.characteristics)
        .firstWhereOrNull((c) => c.properties.notify || c.properties.indicate);
    // Write 후보
    _txChar ??= services
        .expand((s) => s.characteristics)
        .firstWhereOrNull(
          (c) => c.properties.write || c.properties.writeWithoutResponse,
        );
    if (_rxChar != null || _txChar != null) {
      debugPrint(
        "[BLE] fallback chars -> rx=${_rxChar?.uuid.toString().toLowerCase()} tx=${_txChar?.uuid.toString().toLowerCase()}",
      );
    }
  }

  void _startStatusPolling() {
    _statusPollTimer?.cancel();
    _statusPollTimer = Timer.periodic(
      statusPollInterval,
      (_) async {
        await queryStatus();
        await _checkLinkHealth();
      },
    );
  }

  void _markRx() {
    _lastRxTime = DateTime.now();
    _consecutiveTxFail = 0;
  }

  Future<void> _checkLinkHealth() async {
    if (!connected) return;
    if (_lastRxTime == null) return;
    final elapsed = DateTime.now().difference(_lastRxTime!);
    if (elapsed > _linkTimeout) {
      await _handleUnhealthy("링크 끊김 감지");
    }
  }

  Future<void> _handleUnhealthy(String reason) async {
    if (connecting) return;
    statusText = "$reason - 재연결 중";
    notifyListeners();
    await disconnect();
    await startScan(autoConnect: true, forManualAdd: false);
  }
}
