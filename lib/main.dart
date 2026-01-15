import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'core/ble_manager.dart';
import 'core/protocol.dart';
import 'core/storage.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final storage = StorageRepo();
  await storage.init();
  final manager = BleManager(storage: storage);
  await manager.init();
  runApp(MyApp(manager: manager));
}

class MyApp extends StatelessWidget {
  final BleManager manager;
  const MyApp({super.key, required this.manager});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider.value(
      value: manager,
      child: MaterialApp(
        title: 'BLE 주차잠금장치',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: Colors.orange),
          useMaterial3: true,
        ),
        home: const HomeScreen(),
        debugShowCheckedModeBanner: false,
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  bool _sendingUp = false;
  bool _sendingDown = false;
  @override
  void initState() {
    super.initState();
    final mgr = context.read<BleManager>();
    Future.microtask(() async {
      await mgr.ensurePermissions();
      if (mgr.hasRemembered) {
        await mgr.startScan(autoConnect: true, forManualAdd: false);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return Consumer<BleManager>(
      builder: (context, m, _) {
        final headline = m.selectedDevice?.deviceName?.isNotEmpty == true
            ? m.selectedDevice!.deviceName!
            : m.addrHex;
        final subtitle = m.connected
            ? "연결됨"
            : m.connecting
            ? "연결 중..."
            : m.scanning || m.autoConnecting
            ? "스캔 중..."
            : "미연결";
        final statusText = m.statusText.isEmpty ? subtitle : m.statusText;

        return Scaffold(
          appBar: AppBar(
            title: const SizedBox.shrink(),
            actions: [
              IconButton(
                icon: const Icon(Icons.settings),
                onPressed: () => _openSettings(context, m),
              ),
            ],
          ),
          body: Container(
            decoration: const BoxDecoration(
              gradient: LinearGradient(
                colors: [Colors.white, Color(0xFFF4F6FB)],
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
              ),
            ),
            child: RefreshIndicator(
              onRefresh: () => m.startScan(
                autoConnect: m.hasRemembered,
                forManualAdd: false,
              ),
              child: SingleChildScrollView(
                physics: const AlwaysScrollableScrollPhysics(),
                child: ConstrainedBox(
                  constraints: BoxConstraints(
                    minHeight:
                        MediaQuery.of(context).size.height - kToolbarHeight,
                  ),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 24,
                      vertical: 32,
                    ),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        const SizedBox(height: 6),
                        Text(
                          headline,
                          style: const TextStyle(
                            fontSize: 28,
                            fontWeight: FontWeight.w600,
                          ),
                          textAlign: TextAlign.center,
                        ),
                        const SizedBox(height: 40),
                        _CircleActionButton(
                          label: "올리기",
                          icon: Icons.arrow_upward,
                          loading: _sendingUp || m.connecting,
                          onPressed: (!m.connected || m.connecting)
                              ? null
                              : () async {
                                  setState(() => _sendingUp = true);
                                  await m.sendUp();
                                  setState(() => _sendingUp = false);
                                },
                        ),
                        const SizedBox(height: 24),
                        _CircleActionButton(
                          label: "내리기",
                          icon: Icons.arrow_downward,
                          loading: _sendingDown || m.connecting,
                          onPressed: (!m.connected || m.connecting)
                              ? null
                              : () async {
                                  setState(() => _sendingDown = true);
                                  await m.sendDown(hold: true);
                                  setState(() => _sendingDown = false);
                                },
                        ),
                        const SizedBox(height: 32),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              m.connected
                                  ? Icons.bluetooth_connected
                                  : Icons.bluetooth_searching,
                              color: m.connected ? Colors.green : Colors.grey,
                            ),
                            const SizedBox(width: 8),
                            Text(
                              subtitle +
                                  (m.connected && m.lastRxTime != null
                                      ? " · 마지막 수신 ${DateTime.now().difference(m.lastRxTime!).inSeconds}s 전"
                                      : ""),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Text(
                          statusText,
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: Colors.grey),
                        ),
                        if (m.scanning || m.connecting || m.autoConnecting)
                          const Padding(
                            padding: EdgeInsets.only(top: 16),
                            child: CircularProgressIndicator(),
                          ),
                        const SizedBox(height: 40),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _CircleActionButton extends StatelessWidget {
  final String label;
  final IconData icon;
  final bool loading;
  final VoidCallback? onPressed;

  const _CircleActionButton({
    required this.label,
    required this.icon,
    required this.loading,
    required this.onPressed,
  });

  @override
  Widget build(BuildContext context) {
    final disabled = onPressed == null;
    return Column(
      children: [
        SizedBox(
          height: 150,
          width: 150,
          child: Stack(
            alignment: Alignment.center,
            children: [
              DecoratedBox(
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  boxShadow: [
                    BoxShadow(
                      color: Colors.black.withOpacity(0.08),
                      blurRadius: 12,
                      spreadRadius: 2,
                      offset: const Offset(0, 8),
                    ),
                  ],
                  gradient: LinearGradient(
                    colors: disabled
                        ? [Colors.grey.shade300, Colors.grey.shade200]
                        : [Colors.orange.shade200, Colors.orange.shade400],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  ),
                ),
                child: Material(
                  color: Colors.transparent,
                  child: InkWell(
                    onTap: disabled || loading ? null : onPressed,
                    customBorder: const CircleBorder(),
                    child: Center(
                      child: Icon(
                        icon,
                        size: 42,
                        color: disabled ? Colors.grey.shade700 : Colors.white,
                      ),
                    ),
                  ),
                ),
              ),
              if (loading)
                SizedBox(
                  height: 170,
                  width: 170,
                  child: CircularProgressIndicator(
                    strokeWidth: 4,
                    valueColor: AlwaysStoppedAnimation<Color>(
                      Colors.orange.shade400,
                    ),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 8),
        Text(
          label,
          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
        ),
      ],
    );
  }
}

Future<void> _openSettings(BuildContext context, BleManager manager) async {
  final addrCtrl = TextEditingController(text: manager.addrHex);
  final holdSecsCtrl = TextEditingController(
    text: manager.holdSecs.toStringAsFixed(1),
  );
  final holdHzCtrl = TextEditingController(
    text: manager.holdHz.toStringAsFixed(1),
  );
  bool autoLower = manager.autoLowerEnabled;
  final pollCtrl = TextEditingController(
    text: manager.statusPollInterval.inSeconds.toString(),
  );

  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    builder: (ctx) {
      return FractionallySizedBox(
        heightFactor: 0.9,
        child: Padding(
          padding: EdgeInsets.only(
            bottom: MediaQuery.of(ctx).viewInsets.bottom,
          ),
          child: StatefulBuilder(
            builder: (ctx, setState) {
              return SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      "설정 저장",
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    ExpansionTile(
                      maintainState: true,
                      tilePadding: EdgeInsets.zero,
                      childrenPadding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 4,
                      ),
                      title: const Text("고급 설정 (주소/유지 파라미터)"),
                      subtitle: const Text("펼쳐서 주소와 hold 시간/주파수를 수정"),
                      children: [
                        TextField(
                          controller: addrCtrl,
                          decoration: const InputDecoration(
                            labelText: "주소 HEX (6/8자리, 기본 FFFFFFFF)",
                          ),
                        ),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(
                              child: TextField(
                                controller: holdSecsCtrl,
                                decoration: const InputDecoration(
                                  labelText: "유지 시간(sec)",
                                ),
                                keyboardType: TextInputType.number,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: TextField(
                                controller: holdHzCtrl,
                                decoration: const InputDecoration(
                                  labelText: "유지 주파수(Hz)",
                                ),
                                keyboardType: TextInputType.number,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                    SwitchListTile(
                      title: const Text("자동 내리기"),
                      value: autoLower,
                      onChanged: (v) {
                        setState(() => autoLower = v);
                        manager.updateConfig(autoLower: v); // 즉시 반영
                      },
                    ),
                    const SizedBox(height: 12),
                    const Text(
                      "등록된 기기",
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 4),
                    if (manager.savedDevices.isEmpty)
                      const Text("저장된 기기가 없습니다. 아래에서 스캔 후 추가하세요.")
                    else
                      ...manager.savedDevices.map((d) {
                        final isSelected =
                            (manager.selectedDevice?.deviceMac ?? "") ==
                            (d.deviceMac ?? "");
                        final perDevicePollCtrl = TextEditingController(
                          text: d.statusPollSec.toStringAsFixed(0),
                        );
                        return Column(
                          children: [
                            RadioListTile<String>(
                              value: d.deviceMac ?? "",
                              groupValue:
                                  manager.selectedDevice?.deviceMac ?? "",
                              onChanged: (v) async {
                                if (v == null || v.isEmpty) return;
                                await manager.selectDeviceByMac(v);
                                pollCtrl.text = manager
                                    .statusPollInterval
                                    .inSeconds
                                    .toString();
                              },
                              title: Text(d.deviceName ?? "(이름 없음)"),
                              subtitle: Text(d.deviceMac ?? ""),
                              secondary: IconButton(
                                icon: const Icon(Icons.delete),
                                onPressed: () async =>
                                    manager.removeDevice(d.deviceMac ?? ""),
                              ),
                            ),
                            Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                              ),
                              child: Row(
                                children: [
                                  const Text("조회 주기(초):"),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: TextField(
                                      controller: perDevicePollCtrl,
                                      keyboardType: TextInputType.number,
                                      decoration: const InputDecoration(
                                        hintText: "초 단위",
                                      ),
                                    ),
                                  ),
                                  TextButton(
                                    onPressed: () async {
                                      final sec =
                                          int.tryParse(
                                            perDevicePollCtrl.text,
                                          ) ??
                                          d.statusPollSec.toInt();
                                      final clamped = sec
                                          .clamp(1, 3600)
                                          .toDouble();
                                      final updated = d.copyWith(
                                        statusPollSec: clamped,
                                        autoLowerEnabled:
                                            manager.autoLowerEnabled,
                                        holdSecs: manager.holdSecs,
                                        holdHz: manager.holdHz,
                                        addrHex: manager.addrHex,
                                      );
                                      await manager.addOrUpdateDevice(
                                        updated,
                                        setSelected: isSelected,
                                        persistSelection: isSelected,
                                      );
                                      if (isSelected) {
                                        manager.updateConfig(
                                          pollInterval: Duration(
                                            seconds: clamped.toInt(),
                                          ),
                                        );
                                        pollCtrl.text = clamped
                                            .toInt()
                                            .toString();
                                        manager.saveSettings(
                                          newStatusPollInterval:
                                              manager.statusPollInterval,
                                        );
                                      }
                                      if (context.mounted) {
                                        ScaffoldMessenger.of(
                                          context,
                                        ).showSnackBar(
                                          const SnackBar(
                                            content: Text("조회 주기가 저장되었습니다."),
                                          ),
                                        );
                                      }
                                    },
                                    child: const Text("저장"),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        );
                      }),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        ElevatedButton.icon(
                          onPressed: () async {
                            await manager.startScan(
                              autoConnect: false,
                              forManualAdd: true,
                            );
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text("스캔을 시작했습니다. 목록을 확인하세요."),
                                ),
                              );
                            }
                          },
                          icon: const Icon(Icons.search),
                          label: Text(manager.scanning ? "스캔 중..." : "스캔하여 추가"),
                        ),
                        const SizedBox(width: 8),
                        TextButton(
                          onPressed: manager.scanning
                              ? () => manager.stopScan()
                              : null,
                          child: const Text("스캔 중지"),
                        ),
                      ],
                    ),
                    if (manager.showScanResults &&
                        manager.scanResults.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      const Text(
                        "스캔 결과(추가하려면 선택)",
                        style: TextStyle(fontWeight: FontWeight.bold),
                      ),
                      ...manager.scanResults.map(
                        (r) => ListTile(
                          title: Text(
                            r.device.platformName.isEmpty
                                ? "(알수없음)"
                                : r.device.platformName,
                          ),
                          subtitle: Text(r.device.remoteId.str),
                          trailing: TextButton(
                            onPressed: () async {
                              await manager.addOrUpdateDevice(
                                RememberedDevice(
                                  deviceName: r.device.platformName,
                                  deviceMac: r.device.remoteId.str,
                                  addrHex: manager.addrHex,
                                  writeUuid: manager.writeUuid,
                                  useExtendedCfg: manager.useExtendedCfg,
                                  holdSecs: manager.holdSecs,
                                  holdHz: manager.holdHz,
                                  autoLowerEnabled: true, // 기본 ON으로 저장
                                  statusPollSec: manager
                                      .statusPollInterval
                                      .inSeconds
                                      .toDouble(),
                                ),
                                setSelected: true,
                                persistSelection: true,
                              );
                              await manager.stopScan();
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(
                                    content: Text("기기가 등록되고 선택되었습니다."),
                                  ),
                                );
                              }
                            },
                            child: const Text("추가"),
                          ),
                        ),
                      ),
                    ],
                    if (manager.hasRemembered)
                      OutlinedButton(
                        onPressed: () async {
                          await manager.clearRemembered();
                          await manager.startScan(autoConnect: false);
                          if (context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text("저장된 장치가 삭제되었습니다.")),
                            );
                          }
                        },
                        child: const Text("저장된 장치 삭제(자동 연결 취소)"),
                      ),
                    const SizedBox(height: 12),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton(
                          onPressed: () => Navigator.of(ctx).pop(),
                          child: const Text("닫기"),
                        ),
                        const SizedBox(width: 8),
                        ElevatedButton(
                          onPressed: () async {
                            try {
                              final addr = normAddr(addrCtrl.text);
                              final hs =
                                  double.tryParse(holdSecsCtrl.text) ??
                                  manager.holdSecs;
                              final hz =
                                  double.tryParse(holdHzCtrl.text) ??
                                  manager.holdHz;
                              final pollSec =
                                  int.tryParse(pollCtrl.text) ??
                                  manager.statusPollInterval.inSeconds;
                              final pollDur = Duration(
                                seconds: pollSec.clamp(1, 3600),
                              );
                              await manager.saveSettings(
                                newAddr: addr,
                                newHoldSecs: hs,
                                newHoldHz: hz,
                                newAutoLower: autoLower,
                                newStatusPollInterval: pollDur,
                              );
                              if (context.mounted) Navigator.of(ctx).pop();
                            } catch (e) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(content: Text("저장 실패: $e")),
                              );
                            }
                          },
                          child: const Text("저장"),
                        ),
                      ],
                    ),
                    const SizedBox(height: 24),
                  ],
                ),
              );
            },
          ),
        ),
      );
    },
  );
}
