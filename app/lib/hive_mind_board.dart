import 'package:flutter/material.dart';
import 'hive_mind_models.dart';
import 'listen_button.dart';

class HiveMindBoard extends StatefulWidget {
  final HiveMindSocket socket;

  const HiveMindBoard({super.key, required this.socket});

  @override
  State<HiveMindBoard> createState() => _HiveMindBoardState();
}

class _HiveMindBoardState extends State<HiveMindBoard> {
  int _selectedSlot = 0;

  @override
  void initState() {
    super.initState();
    widget.socket.addListener(_onStateChanged);
    widget.socket.connect();
  }

  void _onStateChanged() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    widget.socket.removeListener(_onStateChanged);
    super.dispose();
  }

  void _openGuessSheet(int slotIndex) {
    final titleCtrl = TextEditingController();
    final artistCtrl = TextEditingController();

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF16181D),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
      ),
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          16,
          16,
          16,
          MediaQuery.of(ctx).viewInsets.bottom + 16,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              'Submit Guess for Song ${slotIndex + 1}',
              style: const TextStyle(
                color: Colors.white,
                fontSize: 16,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: titleCtrl,
              autofocus: true,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(
                labelText: 'Song Title',
                filled: true,
                fillColor: Color(0xFF232730),
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: artistCtrl,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(
                labelText: 'Artist',
                filled: true,
                fillColor: Color(0xFF232730),
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 14),
            ElevatedButton(
              onPressed: () {
                widget.socket.submitGuess(
                  slotIndex,
                  titleCtrl.text,
                  artistCtrl.text,
                );
                Navigator.pop(ctx);
              },
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF00C853),
                foregroundColor: Colors.black,
                padding: const EdgeInsets.symmetric(vertical: 14),
              ),
              child: const Text(
                'POST TO HIVE MIND',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final state = widget.socket.state;
    final slot = state.slots[_selectedSlot];

    return Scaffold(
      backgroundColor: const Color(0xFF0E1014),
      appBar: AppBar(
        backgroundColor: const Color(0xFF16181D),
        title: const Text('Shortcut Hive Mind'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: Row(
              children: [
                Icon(
                  Icons.circle,
                  size: 10,
                  color: widget.socket.connected
                      ? const Color(0xFF00E676)
                      : Colors.redAccent,
                ),
                const SizedBox(width: 6),
                Text(
                  widget.socket.connected
                      ? '${state.listenerCount} live'
                      : (widget.socket.lastError ?? '0 live'),
                  style: const TextStyle(fontSize: 13),
                ),
              ],
            ),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(12),
            child: Row(
              children: List.generate(3, (i) {
                final s = state.slots[i];
                final isSelected = _selectedSlot == i;
                final isLocked = s.lockedCandidateId != null;

                return Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 4),
                    child: InkWell(
                      onTap: () => setState(() => _selectedSlot = i),
                      borderRadius: BorderRadius.circular(12),
                      child: Container(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        decoration: BoxDecoration(
                          color: isSelected
                              ? const Color(0xFF2563EB)
                              : const Color(0xFF1C2029),
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(
                            color: isLocked
                                ? const Color(0xFF00E676)
                                : Colors.transparent,
                            width: 1.5,
                          ),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Text(
                              s.label,
                              style: const TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            if (isLocked) ...[
                              const SizedBox(width: 4),
                              const Icon(
                                Icons.verified,
                                size: 16,
                                color: Color(0xFF00E676),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  ),
                );
              }),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: SizedBox(
              width: double.infinity,
              child: ListenButton(
                httpBaseUrl: widget.socket.httpBaseUrl,
                roomId: widget.socket.roomId,
                slotIndex: _selectedSlot,
              ),
            ),
          ),
          Expanded(
            child: slot.candidates.isEmpty
                ? const Center(
                    child: Text(
                      'Tap LISTEN & SOLVE above when the radio\nplays the clip, or post a guess below.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Colors.white54),
                    ),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    itemCount: slot.candidates.length,
                    itemBuilder: (context, idx) {
                      final c = slot.candidates[idx];
                      final isLocked = slot.lockedCandidateId == c.id;

                      return Card(
                        color: const Color(0xFF16181D),
                        margin: const EdgeInsets.only(bottom: 10),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                          side: BorderSide(
                            color: isLocked
                                ? const Color(0xFF00E676)
                                : Colors.white12,
                          ),
                        ),
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Row(
                            children: [
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        Flexible(
                                          child: Text(
                                            c.title,
                                            style: const TextStyle(
                                              color: Colors.white,
                                              fontSize: 16,
                                              fontWeight: FontWeight.bold,
                                            ),
                                          ),
                                        ),
                                        const SizedBox(width: 8),
                                        _SourceBadge(
                                          source: c.source,
                                          confidence: c.confidence,
                                        ),
                                      ],
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      '${c.artist} • by ${c.submittedBy}',
                                      style: const TextStyle(
                                        color: Colors.white60,
                                        fontSize: 12,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  IconButton(
                                    icon: Icon(
                                      Icons.arrow_upward,
                                      color: c.myVote == 1
                                          ? const Color(0xFF00E676)
                                          : Colors.white54,
                                    ),
                                    onPressed: () => widget.socket.sendVote(
                                      slot.slotIndex,
                                      c.id,
                                      c.myVote == 1 ? 0 : 1,
                                    ),
                                  ),
                                  Text(
                                    '${c.score}',
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontWeight: FontWeight.bold,
                                      fontSize: 15,
                                    ),
                                  ),
                                  IconButton(
                                    icon: Icon(
                                      Icons.arrow_downward,
                                      color: c.myVote == -1
                                          ? Colors.redAccent
                                          : Colors.white54,
                                    ),
                                    onPressed: () => widget.socket.sendVote(
                                      slot.slotIndex,
                                      c.id,
                                      c.myVote == -1 ? 0 : -1,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openGuessSheet(_selectedSlot),
        backgroundColor: const Color(0xFF2563EB),
        foregroundColor: Colors.white,
        icon: const Icon(Icons.add),
        label: Text('Guess Song ${_selectedSlot + 1}'),
      ),
    );
  }
}

class _SourceBadge extends StatelessWidget {
  final String source;
  final int? confidence;

  const _SourceBadge({required this.source, this.confidence});

  @override
  Widget build(BuildContext context) {
    final isAi = source != 'human';
    final label = isAi
        ? '${source.toUpperCase()}${confidence != null ? ' $confidence%' : ''}'
        : 'HUMAN';

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(
        color: isAi ? const Color(0xFF1E3A8A) : const Color(0xFF374151),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        label,
        style: const TextStyle(
          color: Colors.white,
          fontSize: 10,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}
