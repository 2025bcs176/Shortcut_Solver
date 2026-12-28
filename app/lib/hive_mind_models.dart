import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

class SongCandidate {
  final String id;
  final String title;
  final String artist;
  final String source;
  final int? confidence;
  final int upvotes;
  final int downvotes;
  final int score;
  final String submittedBy;
  final int myVote;

  const SongCandidate({
    required this.id,
    required this.title,
    required this.artist,
    required this.source,
    this.confidence,
    required this.upvotes,
    required this.downvotes,
    required this.score,
    required this.submittedBy,
    this.myVote = 0,
  });

  factory SongCandidate.fromJson(Map<String, dynamic> json) {
    return SongCandidate(
      id: json['id'] as String,
      title: json['title'] as String,
      artist: json['artist'] as String,
      source: (json['source'] ?? 'human') as String,
      confidence: json['confidence'] as int?,
      upvotes: (json['upvotes'] ?? 0) as int,
      downvotes: (json['downvotes'] ?? 0) as int,
      score: (json['score'] ?? 0) as int,
      submittedBy: (json['submitted_by'] ?? 'anon') as String,
      myVote: (json['my_vote'] ?? 0) as int,
    );
  }
}

class SongSlotState {
  final int slotIndex;
  final String label;
  final String? lockedCandidateId;
  final List<SongCandidate> candidates;

  const SongSlotState({
    required this.slotIndex,
    required this.label,
    this.lockedCandidateId,
    required this.candidates,
  });

  factory SongSlotState.fromJson(Map<String, dynamic> json) {
    final list = (json['candidates'] as List<dynamic>? ?? [])
        .map((e) => SongCandidate.fromJson(e as Map<String, dynamic>))
        .toList();
    return SongSlotState(
      slotIndex: json['slot_index'] as int,
      label: json['label'] as String,
      lockedCandidateId: json['locked_candidate_id'] as String?,
      candidates: list,
    );
  }
}

class HiveMindRoomState {
  final String roomId;
  final int listenerCount;
  final List<SongSlotState> slots;

  const HiveMindRoomState({
    required this.roomId,
    required this.listenerCount,
    required this.slots,
  });

  factory HiveMindRoomState.empty(String roomId) => HiveMindRoomState(
        roomId: roomId,
        listenerCount: 0,
        slots: List.generate(
          3,
          (i) => SongSlotState(slotIndex: i, label: 'Song ${i + 1}', candidates: []),
        ),
      );

  factory HiveMindRoomState.fromJson(Map<String, dynamic> json) {
    final slots = (json['slots'] as List<dynamic>? ?? [])
        .map((e) => SongSlotState.fromJson(e as Map<String, dynamic>))
        .toList();
    return HiveMindRoomState(
      roomId: json['room_id'] as String,
      listenerCount: (json['listener_count'] ?? 1) as int,
      slots: slots,
    );
  }
}

class HiveMindSocket extends ChangeNotifier {
  final String wsUrl;
  final String httpBaseUrl;
  final String clientId;
  final String roomId;

  WebSocketChannel? _channel;
  StreamSubscription? _sub;
  Timer? _reconnectTimer;
  bool _disposed = false;
  bool connected = false;
  String? lastError;
  late HiveMindRoomState state;

  HiveMindSocket({
    required this.wsUrl,
    required this.httpBaseUrl,
    required this.clientId,
    required this.roomId,
  }) {
    state = HiveMindRoomState.empty(roomId);
  }

  void connect() {
    if (_disposed) return;
    _reconnectTimer?.cancel();
    _sub?.cancel();
    _channel?.sink.close();

    try {
      _channel = WebSocketChannel.connect(
        Uri.parse('$wsUrl/$roomId?client_id=$clientId'),
      );
      lastError = null;

      _sub = _channel!.stream.listen(
        (event) {
          connected = true;
          lastError = null;
          final data = jsonDecode(event as String) as Map<String, dynamic>;
          if (data['type'] == 'room_state') {
            state = HiveMindRoomState.fromJson(data);
          }
          notifyListeners();
        },
        onDone: () {
          connected = false;
          notifyListeners();
          _scheduleReconnect();
        },
        onError: (err) {
          connected = false;
          lastError = 'Reconnecting...';
          notifyListeners();
          _scheduleReconnect();
        },
      );
    } catch (e) {
      connected = false;
      lastError = 'Offline - retrying';
      notifyListeners();
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    if (_disposed) return;
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(const Duration(seconds: 3), connect);
  }

  void sendVote(int slotIndex, String candidateId, int direction) {
    _channel?.sink.add(jsonEncode({
      'type': 'vote',
      'slot_index': slotIndex,
      'candidate_id': candidateId,
      'direction': direction,
      'client_id': clientId,
    }));
  }

  void submitGuess(int slotIndex, String title, String artist) {
    if (title.trim().isEmpty) return;
    _channel?.sink.add(jsonEncode({
      'type': 'submit_guess',
      'slot_index': slotIndex,
      'title': title.trim(),
      'artist': artist.trim().isEmpty ? 'Unknown' : artist.trim(),
      'client_id': clientId,
    }));
  }

  @override
  void dispose() {
    _disposed = true;
    _reconnectTimer?.cancel();
    _sub?.cancel();
    _channel?.sink.close();
    super.dispose();
  }
}
