import 'dart:convert';

import 'package:collection/collection.dart';

const String wake = "12345678";
const String hdr = "EB90";
const String uuidRx = "0000fff1-0000-1000-8000-00805f9b34fb"; // Notify
const List<String> uuidTxFallbacks = [
  "0000fff2-0000-1000-8000-00805f9b34fb",
  "0000fff1-0000-1000-8000-00805f9b34fb",
];

const Map<int, String> stateMap = {
  0x00: "승강 중",
  0x10: "정상 올림",
  0x20: "정상 내림",
  0x22: "내리고 휴면",
  0x23: "임시 내림(통신복구 시 해제)",
  0x1F: "장애물 후 올림",
  0x2F: "장애물 후 내림",
  0xFF: "이상",
};

String toHex(int n, {int width = 2}) =>
    n.toRadixString(16).padLeft(width, "0").toUpperCase();

String normAddr(String raw) {
  final cleaned = raw.replaceAll(RegExp(r"[^0-9A-Fa-f]"), "").toUpperCase();
  if (cleaned.length == 6 || cleaned.length == 8) {
    return cleaned;
  }
  throw FormatException("주소는 6 또는 8자리 HEX여야 합니다 (예: 33ED4A / FFFFFFFF)");
}

String buildPayload(String addrHex, String bodyHex) {
  return "$wake$hdr$addrHex$bodyHex\r\n";
}

String? parseAckLine(String text) {
  final hexpart = text.replaceAll(RegExp(r"[^0-9A-Fa-f]"), "");
  if (hexpart.length < 6) return null;
  final tail = hexpart.substring(hexpart.length - 6);
  try {
    final cmd = int.parse(tail.substring(2, 4), radix: 16);
    final code = int.parse(tail.substring(4, 6), radix: 16);
    return "cmd=0x${toHex(cmd)} code=0x${toHex(code)}";
  } catch (_) {
    return null;
  }
}

class ExtStatus {
  final String addrGuess;
  final int stateCode;
  final String stateText;
  final double vbat;
  final int faultByte;
  final int trailerOp;
  final int trailerCode;
  final List<String> rawBytes;

  ExtStatus({
    required this.addrGuess,
    required this.stateCode,
    required this.stateText,
    required this.vbat,
    required this.faultByte,
    required this.trailerOp,
    required this.trailerCode,
    required this.rawBytes,
  });
}

ExtStatus? decodeExtStatus(String text) {
  final h = text.replaceAll(RegExp(r"[^0-9A-Fa-f]"), "").toUpperCase();
  if (!h.startsWith("1ACF01FF")) return null;
  final parts = RegExp(
    r"[0-9A-F]{2}",
  ).allMatches(h).map((m) => m.group(0)!).toList();
  if (parts.length < 12) return null;
  try {
    final addrGuess = parts.sublist(4, 8).join();
    final stateCode = int.parse(parts[9], radix: 16);
    final stateText = stateMap[stateCode] ?? "0x${toHex(stateCode)}";
    final vbatRaw = int.parse(parts[10], radix: 16);
    final vbat = vbatRaw / 10.0;
    final faultByte = int.parse(parts[11], radix: 16);
    final trailerOp = int.parse(parts[parts.length - 2], radix: 16);
    final trailerCode = int.parse(parts.last, radix: 16);
    return ExtStatus(
      addrGuess: addrGuess,
      stateCode: stateCode,
      stateText: stateText,
      vbat: vbat,
      faultByte: faultByte,
      trailerOp: trailerOp,
      trailerCode: trailerCode,
      rawBytes: parts,
    );
  } catch (_) {
    return null;
  }
}

String describeExtStatus(ExtStatus info) {
  final pieces = <String>[
    "addr=${info.addrGuess}",
    "state=${info.stateText}",
    "Vbat=${info.vbat.toStringAsFixed(2)}V",
    "fault=0x${toHex(info.faultByte)}",
    "tail=0x${toHex(info.trailerOp)} 0x${toHex(info.trailerCode)}",
  ];
  return pieces.join(" | ");
}

String bytesToAscii(List<int> bytes) =>
    const AsciiDecoder(allowInvalid: true).convert(bytes).trim();
