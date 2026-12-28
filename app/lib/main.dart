import 'package:flutter/material.dart';
import 'hive_mind_models.dart';
import 'hive_mind_board.dart';

void main() => runApp(const ShortcutSolverApp());

class ShortcutSolverApp extends StatelessWidget {
  const ShortcutSolverApp({super.key});

  @override
  Widget build(BuildContext context) {
    final socket = HiveMindSocket(
      wsUrl: 'wss://shortcut-solver.onrender.com/ws/room',
      httpBaseUrl: 'https://shortcut-solver.onrender.com',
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
