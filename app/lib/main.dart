import 'package:flutter/material.dart';

import 'hive_mind_models.dart';
import 'hive_mind_board.dart';

void main() => runApp(const ShortcutSolverApp());

class ShortcutSolverApp extends StatelessWidget {
  const ShortcutSolverApp({super.key});

  @override
  Widget build(BuildContext context) {
    final socket = HiveMindSocket(
      // Replace with your laptop's LAN IP (or 10.0.2.2 for Android emulator)
      wsUrl: 'ws://192.168.100.20:8000/ws/room',
      clientId: 'pixel5_david',
      roomId: 'kiis_shortcut_live',
    );

    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark(),
      home: HiveMindBoard(socket: socket),
    );
  }
}
