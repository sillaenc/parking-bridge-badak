import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

class RememberedDevice {
  final String? deviceName;
  final String? deviceMac;
  final String addrHex;
  final String writeUuid;
  final bool useExtendedCfg;
  final double holdSecs;
  final double holdHz;
  final bool autoLowerEnabled;
  final double statusPollSec;

  const RememberedDevice({
    required this.deviceName,
    required this.deviceMac,
    required this.addrHex,
    required this.writeUuid,
    required this.useExtendedCfg,
    required this.holdSecs,
    required this.holdHz,
    required this.autoLowerEnabled,
    required this.statusPollSec,
  });

  Map<String, dynamic> toJson() => {
        "deviceName": deviceName,
        "deviceMac": deviceMac,
        "addrHex": addrHex,
        "writeUuid": writeUuid,
        "useExtendedCfg": useExtendedCfg,
        "holdSecs": holdSecs,
        "holdHz": holdHz,
        "autoLowerEnabled": autoLowerEnabled,
        "statusPollSec": statusPollSec,
      };

  static RememberedDevice fromJson(Map<String, dynamic> json) {
    return RememberedDevice(
      deviceName: json["deviceName"] as String?,
      deviceMac: json["deviceMac"] as String?,
      addrHex: (json["addrHex"] as String?) ?? "FFFFFFFF",
      writeUuid:
          (json["writeUuid"] as String?) ??
          "0000fff2-0000-1000-8000-00805f9b34fb",
      useExtendedCfg: (json["useExtendedCfg"] as bool?) ?? false,
      holdSecs: (json["holdSecs"] as num?)?.toDouble() ?? 2.0,
      holdHz: (json["holdHz"] as num?)?.toDouble() ?? 5.0,
      autoLowerEnabled: (json["autoLowerEnabled"] as bool?) ?? true,
      statusPollSec: (json["statusPollSec"] as num?)?.toDouble() ?? 5.0,
    );
  }

  RememberedDevice copyWith({
    String? deviceName,
    String? deviceMac,
    String? addrHex,
    String? writeUuid,
    bool? useExtendedCfg,
    double? holdSecs,
    double? holdHz,
    bool? autoLowerEnabled,
    double? statusPollSec,
  }) {
    return RememberedDevice(
      deviceName: deviceName ?? this.deviceName,
      deviceMac: deviceMac ?? this.deviceMac,
      addrHex: addrHex ?? this.addrHex,
      writeUuid: writeUuid ?? this.writeUuid,
      useExtendedCfg: useExtendedCfg ?? this.useExtendedCfg,
      holdSecs: holdSecs ?? this.holdSecs,
      holdHz: holdHz ?? this.holdHz,
      autoLowerEnabled: autoLowerEnabled ?? this.autoLowerEnabled,
      statusPollSec: statusPollSec ?? this.statusPollSec,
    );
  }
}

class StorageRepo {
  SharedPreferences? _prefs;

  static const _devicesKey = "savedDevices";
  static const _selectedKey = "selectedDeviceMac";

  Future<void> init() async {
    _prefs ??= await SharedPreferences.getInstance();
  }

  SharedPreferences get _p {
    final p = _prefs;
    if (p == null) {
      throw StateError("Storage not initialized");
    }
    return p;
  }

  Future<List<RememberedDevice>> loadDevices() async {
    await init();
    // 레거시 단일 저장값을 리스트로 마이그레이션
    if (_p.getBool("remembered") == true &&
        (!_p.containsKey(_devicesKey) || _p.getString(_devicesKey)!.isEmpty)) {
      final legacy = RememberedDevice(
        deviceName: _p.getString("deviceName"),
        deviceMac: _p.getString("deviceMac"),
        addrHex: _p.getString("addrHex") ?? "FFFFFFFF",
        writeUuid:
            _p.getString("writeUuid") ?? "0000fff2-0000-1000-8000-00805f9b34fb",
        useExtendedCfg: _p.getBool("useExtendedCfg") ?? false,
        holdSecs: _p.getDouble("holdSecs") ?? 2.0,
        holdHz: _p.getDouble("holdHz") ?? 5.0,
        autoLowerEnabled: _p.getBool("autoLowerEnabled") ?? true,
        statusPollSec: 5.0,
      );
      await saveDevices([legacy], selectedMac: legacy.deviceMac ?? "");
    }

    final raw = _p.getString(_devicesKey);
    if (raw == null || raw.isEmpty) return [];
    try {
      final decoded = jsonDecode(raw) as List<dynamic>;
      return decoded
          .map((e) => RememberedDevice.fromJson(e as Map<String, dynamic>))
          .toList();
    } catch (_) {
      return [];
    }
  }

  Future<void> saveDevices(
    List<RememberedDevice> devices, {
    String? selectedMac,
  }) async {
    final payload = jsonEncode(devices.map((e) => e.toJson()).toList());
    await _p.setString(_devicesKey, payload);
    if (selectedMac != null) {
      await _p.setString(_selectedKey, selectedMac);
    }
  }

  String? loadSelectedMac() {
    return _p.getString(_selectedKey);
  }

  Future<void> clearAllDevices() async {
    await _p.remove(_devicesKey);
    await _p.remove(_selectedKey);
    await _p.remove("remembered");
    await _p.remove("deviceName");
    await _p.remove("deviceMac");
  }
}
