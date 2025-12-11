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

  BluetoothDevice? _device;
  BluetoothCharacteristic? _rxChar;
  BluetoothCharacteristic? _txChar;

  StreamSubscription<List<ScanResult>>? _scanSub;
  StreamSubscription<BluetoothConnectionState>? _connSub;
  StreamSubscription<List<int>>? _notifySub;
  Timer? _statusPollTimer;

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

  Future<void> startScan({bool autoConnect = false}) async {
    if (scanning) return;
    _autoScanLoopEnabled = autoConnect && hasSelected;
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
          await connectTo(match.device);
        }
      }
    });

    await FlutterBluePlus.startScan(timeout: const Duration(seconds: 8));
    scanning = false;
    autoConnecting = false;
    statusText = scanResults.isEmpty ? "주변 장치 없음" : "스캔 완료";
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
        _cleanupConnection();
        _scheduleAutoScan();
      }
    });

    await _device?.connect(autoConnect: false);
  }

  Future<void> _postConnect() async {
    connecting = false;
    statusText = "서비스 검색 중…";
    notifyListeners();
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
    notifyListeners();

    await queryStatus();
    await Future.delayed(const Duration(milliseconds: 600));
    await _triggerAutoLowerIfNeeded();
    _startStatusPolling();
  }

  void _onNotify(List<int> data) {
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
    await _txCmd("0101");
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
      await _txCmd(bodyHex);
      await Future.delayed(Duration(milliseconds: intervalMs));
    }
  }

  Future<void> _txCmd(String bodyHex) async {
    if (_txChar == null) {
      statusText = "전송 실패: Write 특성을 찾지 못했습니다.";
      notifyListeners();
      return;
    }
    final payload = buildPayload(addrHex, bodyHex);
    final bytes = utf8.encode(payload);
    try {
      await _txChar!.write(bytes, withoutResponse: false);
      statusText =
          "[TX] $bodyHex via ${_txChar!.uuid.toString().toLowerCase()}";
    } catch (e) {
      statusText = "전송 실패: $e";
    }
    notifyListeners();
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
    _rxChar = null;
    _txChar = null;
    _device = null;
    notifyListeners();
    _scheduleAutoScan();
  }

  Future<void> stopScan() async {
    await _scanSub?.cancel();
    await FlutterBluePlus.stopScan();
    scanning = false;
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

  void _scheduleAutoScan() {
    if (_autoScanScheduled) return;
    _autoScanScheduled = true;
    Future.delayed(const Duration(seconds: 3), () async {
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
      (_) async => await queryStatus(),
    );
  }
}
