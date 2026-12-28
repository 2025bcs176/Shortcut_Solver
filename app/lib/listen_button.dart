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
  final int slotIndex;

  const ListenButton({
    super.key,
    required this.httpBaseUrl,
    required this.roomId,
    required this.slotIndex,
  });

  @override
  State<ListenButton> createState() => _ListenButtonState();
}

class _ListenButtonState extends State<ListenButton> {
  final AudioRecorder _recorder = AudioRecorder();
  bool _isRecording = false;
  bool _isSolving = false;
  String? _statusText;

  Future<void> _listenAndSolve() async {
    if (_isRecording || _isSolving) return;

    final hasPerm = await _recorder.hasPermission();
    if (!hasPerm) {
      _showStatus('Microphone permission denied');
      return;
    }

    final dir = await getTemporaryDirectory();
    final path = '${dir.path}/shortcut_clip.wav';

    setState(() {
      _isRecording = true;
      _statusText = 'Listening (4s)...';
    });

    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: path,
    );

    await Future.delayed(const Duration(seconds: 4));
    final recordedPath = await _recorder.stop();

    if (!mounted) return;
    setState(() {
      _isRecording = false;
      _isSolving = true;
      _statusText = 'Identifying Song ${widget.slotIndex + 1}...';
    });

    if (recordedPath == null) {
      _finish('Recording failed');
      return;
    }

    try {
      final uri = Uri.parse(
        '${widget.httpBaseUrl}/solve?room_id=${widget.roomId}&slot_index=${widget.slotIndex}',
      );
      final req = http.MultipartRequest('POST', uri)
        ..files.add(await http.MultipartFile.fromPath('file', recordedPath));

      final streamed = await req.send().timeout(const Duration(seconds: 30));
      final body = await streamed.stream.bytesToString();
      final json = jsonDecode(body) as Map<String, dynamic>;

      if (json['status'] == 'ok' && json['match'] != null) {
        final m = json['match'] as Map<String, dynamic>;
        _finish('Found: ${m['title']} — ${m['artist']}');
      } else {
        _finish('No match found. Try closer to speaker!');
      }
    } catch (e) {
      _finish('Server busy or offline. Try again.');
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
      SnackBar(content: Text(msg), duration: const Duration(seconds: 3)),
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
          onPressed: (_isRecording || _isSolving) ? null : _listenAndSolve,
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
                ? 'LISTENING...'
                : (_isSolving
                    ? 'SOLVING...'
                    : 'LISTEN & SOLVE SONG ${widget.slotIndex + 1}'),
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
