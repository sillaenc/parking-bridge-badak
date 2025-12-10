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

  const RememberedDevice({
    required this.deviceName,
    required this.deviceMac,
    required this.addrHex,
    required this.writeUuid,
    required this.useExtendedCfg,
    required this.holdSecs,
    required this.holdHz,
    required this.autoLowerEnabled,
  });

  Map<String, dynamic> toMap() => {
    "deviceName": deviceName,
    "deviceMac": deviceMac,
    "addrHex": addrHex,
    "writeUuid": writeUuid,
    "useExtendedCfg": useExtendedCfg,
    "holdSecs": holdSecs,
    "holdHz": holdHz,
    "autoLowerEnabled": autoLowerEnabled,
  };

  static RememberedDevice fromPrefs(SharedPreferences prefs) {
    return RememberedDevice(
      deviceName: prefs.getString("deviceName"),
      deviceMac: prefs.getString("deviceMac"),
      addrHex: prefs.getString("addrHex") ?? "FFFFFFFF",
      writeUuid:
          prefs.getString("writeUuid") ??
          "0000fff2-0000-1000-8000-00805f9b34fb",
      useExtendedCfg: prefs.getBool("useExtendedCfg") ?? false,
      holdSecs: prefs.getDouble("holdSecs") ?? 2.0,
      holdHz: prefs.getDouble("holdHz") ?? 5.0,
      autoLowerEnabled: prefs.getBool("autoLowerEnabled") ?? true,
    );
  }
}

class StorageRepo {
  SharedPreferences? _prefs;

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

  Future<RememberedDevice> load() async {
    await init();
    return RememberedDevice.fromPrefs(_p);
  }

  Future<void> save(RememberedDevice d) async {
    await _p.setString("deviceName", d.deviceName ?? "");
    await _p.setString("deviceMac", d.deviceMac ?? "");
    await _p.setString("addrHex", d.addrHex);
    await _p.setString("writeUuid", d.writeUuid);
    await _p.setBool("useExtendedCfg", d.useExtendedCfg);
    await _p.setDouble("holdSecs", d.holdSecs);
    await _p.setDouble("holdHz", d.holdHz);
    await _p.setBool("autoLowerEnabled", d.autoLowerEnabled);
    await _p.setBool("remembered", true);
  }

  Future<void> clearRemembered() async {
    await _p.remove("remembered");
    await _p.remove("deviceName");
    await _p.remove("deviceMac");
  }

  bool get isRemembered => _p.getBool("remembered") ?? false;
}
