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
  @override
  void initState() {
    super.initState();
    final mgr = context.read<BleManager>();
    Future.microtask(() async {
      await mgr.ensurePermissions();
      await mgr.startScan(autoConnect: mgr.hasRemembered);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Consumer<BleManager>(
      builder: (context, m, _) {
        return Scaffold(
          appBar: AppBar(
            title: const Text('BLE 주차잠금장치'),
            actions: [
              IconButton(
                icon: const Icon(Icons.settings),
                onPressed: () => _openSettings(context, m),
              ),
            ],
          ),
          body: RefreshIndicator(
            onRefresh: () => m.startScan(autoConnect: m.hasRemembered),
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                _StatusCard(manager: m),
                const SizedBox(height: 12),
                _RememberRow(manager: m),
                const SizedBox(height: 12),
                _ControlPanel(manager: m),
                const SizedBox(height: 12),
                if (m.scanning || m.connecting || m.autoConnecting)
                  Center(
                    child: Column(
                      children: [
                        const SizedBox(height: 12),
                        const CircularProgressIndicator(),
                        const SizedBox(height: 8),
                        Text(m.statusText),
                      ],
                    ),
                  )
                else
                  Text("상태: ${m.statusText}"),
                const SizedBox(height: 12),
                _DeviceList(manager: m),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _StatusCard extends StatelessWidget {
  final BleManager manager;
  const _StatusCard({required this.manager});

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  manager.connected
                      ? Icons.bluetooth_connected
                      : Icons.bluetooth_searching,
                  color: manager.connected ? Colors.blue : Colors.grey,
                ),
                const SizedBox(width: 8),
                Text(manager.connected ? "연결됨" : "미연결"),
              ],
            ),
            if (manager.lastStatusLine.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                "최근 상태: ${manager.lastStatusLine}",
                style: const TextStyle(fontSize: 13),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _RememberRow extends StatelessWidget {
  final BleManager manager;
  const _RememberRow({required this.manager});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text("기억하기(다음 자동 연결)", style: TextStyle(fontSize: 14)),
            value: manager.rememberFlag,
            onChanged: (v) => manager.setRememberFlag(v ?? true),
          ),
        ),
      ],
    );
  }
}

class _ControlPanel extends StatelessWidget {
  final BleManager manager;
  const _ControlPanel({required this.manager});

  @override
  Widget build(BuildContext context) {
    final disabled = !manager.connected;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text("제어", style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: ElevatedButton.icon(
                    onPressed: disabled ? null : () => manager.sendUp(),
                    icon: const Icon(Icons.arrow_upward),
                    label: const Text("올리기"),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: ElevatedButton.icon(
                    onPressed: disabled
                        ? null
                        : () => manager.sendDown(hold: true),
                    icon: const Icon(Icons.arrow_downward),
                    label: const Text("내리기"),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Chip(
                  label: Text(
                    "자동 내리기: ${manager.autoLowerEnabled ? 'ON' : 'OFF'}",
                  ),
                  backgroundColor: manager.autoLowerEnabled
                      ? Colors.green.shade100
                      : Colors.grey.shade300,
                ),
                const SizedBox(width: 8),
                Flexible(child: Chip(label: Text("주소 ${manager.addrHex}"))),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _DeviceList extends StatelessWidget {
  final BleManager manager;
  const _DeviceList({required this.manager});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text("주변 기기", style: TextStyle(fontWeight: FontWeight.bold)),
            TextButton(
              onPressed: manager.scanning
                  ? null
                  : () => manager.startScan(autoConnect: manager.hasRemembered),
              child: const Text("재검색"),
            ),
          ],
        ),
        if (manager.scanResults.isEmpty)
          const Padding(padding: EdgeInsets.all(12), child: Text("스캔 결과 없음"))
        else
          ...manager.scanResults.map((r) {
            return Card(
              child: ListTile(
                title: Text(
                  r.device.platformName.isEmpty
                      ? "(알수없음)"
                      : r.device.platformName,
                ),
                subtitle: Text(r.device.remoteId.str),
                trailing: ElevatedButton(
                  onPressed: () => manager.connectTo(r.device),
                  child: const Text("연결"),
                ),
              ),
            );
          }),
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

  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    builder: (ctx) {
      return Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
        child: StatefulBuilder(
          builder: (ctx, setState) {
            return Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    "설정 저장",
                    style: TextStyle(fontWeight: FontWeight.bold),
                  ),
                  TextField(
                    controller: addrCtrl,
                    decoration: const InputDecoration(
                      labelText: "주소 HEX (6/8자리, 기본 FFFFFFFF)",
                    ),
                  ),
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
                  SwitchListTile(
                    title: const Text("자동 내리기"),
                    value: autoLower,
                    onChanged: (v) {
                      setState(() => autoLower = v);
                      manager.updateConfig(autoLower: v); // 즉시 반영
                    },
                  ),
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
                            await manager.saveSettings(
                              newAddr: addr,
                              newHoldSecs: hs,
                              newHoldHz: hz,
                              newAutoLower: autoLower,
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
                ],
              ),
            );
          },
        ),
      );
    },
  );
}
