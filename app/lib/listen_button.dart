import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

class ListenButton extends StatefulWidget {
  final String httpBaseUrl;
  final String roomId;

  const ListenButton({
    super.key,
    required this.httpBaseUrl,
    required this.roomId,
  });

  @override
  State<ListenButton> createState() => _ListenButtonState();
}

class _ListenButtonState extends State<ListenButton> {
  final AudioRecorder _recorder = AudioRecorder();
  bool _isRecording = false;
  bool _isSolving = false;
  String? _statusText;

  Future<void> _listenAndSolveAll() async {
    if (_isRecording || _isSolving) return;

    final hasPerm = await _recorder.hasPermission();
    if (!hasPerm) {
      _showStatus('Microphone permission denied');
      return;
    }

    final dir = await getTemporaryDirectory();
    final path = '${dir.path}/shortcut_all.wav';

    setState(() {
      _isRecording = true;
      _statusText = 'Listening to all 3 songs (6s)...';
    });

    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: path,
    );

    await Future.delayed(const Duration(seconds: 6));
    final recordedPath = await _recorder.stop();

    if (!mounted) return;
    setState(() {
      _isRecording = false;
      _isSolving = true;
      _statusText = 'Solving 3 overlapping 3.0s windows (max 2 parallel)...';
    });

    if (recordedPath == null) {
      _finish('Recording failed');
      return;
    }

    try {
      final uri = Uri.parse(
        '${widget.httpBaseUrl}/solve_all?room_id=${widget.roomId}',
      );
      final req = http.MultipartRequest('POST', uri)
        ..files.add(await http.MultipartFile.fromPath('file', recordedPath));

      final streamed = await req.send().timeout(const Duration(seconds: 45));
      final body = await streamed.stream.bytesToString();
      if (streamed.statusCode != 200) {
        _finish('Server error ${streamed.statusCode}');
        return;
      }

      final json = jsonDecode(body) as Map<String, dynamic>;
      final foundCount = json['found_count'] ?? 0;
      if (foundCount > 0) {
        _finish('Found $foundCount/3 unique songs! Check all 3 tabs.');
      } else {
        final matches = (json['matches'] as List<dynamic>? ?? []);
        final firstDebug = matches.isNotEmpty ? (matches[0]['debug'] ?? 'empty') : 'empty';
        _finish('No match ($firstDebug)');
      }
    } catch (e) {
      _finish('Error: ${e.runtimeType}');
    } finally {
      try {
        File(recordedPath).deleteSync();
      } catch (_) {}
    }
  }

  void _finish(String msg) {
    if (!mounted) return;
    setState(() {
      _isSolving = false;
      _statusText = msg;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg), duration: const Duration(seconds: 5)),
    );
  }

  void _showStatus(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  void dispose() {
    _recorder.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = _isRecording
        ? Colors.redAccent
        : (_isSolving ? Colors.amber : const Color(0xFF00C853));

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        ElevatedButton.icon(
          onPressed: (_isRecording || _isSolving) ? null : _listenAndSolveAll,
          style: ElevatedButton.styleFrom(
            backgroundColor: color,
            disabledBackgroundColor: color.withOpacity(0.75),
            foregroundColor: Colors.black,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
            ),
          ),
          icon: _isSolving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    color: Colors.black,
                  ),
                )
              : Icon(_isRecording ? Icons.hearing : Icons.mic),
          label: Text(
            _isRecording
                ? 'LISTENING (6s)...'
                : (_isSolving
                    ? 'SOLVING ALL 3...'
                    : 'LISTEN & SOLVE ALL 3 SONGS'),
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
        ),
        if (_statusText != null) ...[
          const SizedBox(height: 6),
          Text(
            _statusText!,
            style: const TextStyle(color: Colors.white70, fontSize: 12),
          ),
        ],
      ],
    );
  }
}
