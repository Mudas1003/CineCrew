"""Advisory screenplay quality heuristics; not a runtime predictor."""
import re
from collections import Counter


def assess_scene(scene, target_words, character_count, mode):
    metrics = scene['quality_metrics']
    words = metrics['word_count']
    blocks = scene['blocks']
    lines = [re.sub(r'[^\w\s]', '', b['text'].casefold()).strip()
             for b in blocks if b['type'] == 'dialogue']
    counts = Counter(line for line in lines if len(line.split()) >= 4)
    repeats = sum(n - 1 for n in counts.values())
    ratio = words / max(1, target_words)
    warnings = []
    if ratio < .65:
        warnings.append('Scene may be shorter than its planned runtime.')
    if metrics['action_count'] < 2:
        warnings.append('Consider adding distinct visual action beats.')
    if character_count >= 2 and len(metrics['speakers']) < 2:
        warnings.append('Limited character interaction; review if intentional.')
    if repeats:
        warnings.append('Repeated dialogue detected; review for intentional repetition.')
    score = round(60 * min(ratio, 1) + 20 * min(metrics['action_count']/3, 1)
                  + 20 * (min(len(metrics['speakers'])/2, 1) if character_count >= 2 else 1)
                  - min(20, repeats * 5), 2)
    # Silent scenes and deliberate repetition are valid creative choices.
    retry = ratio < .80
    return {'score': score, 'word_target': target_words, 'word_ratio': round(ratio, 3),
            'repeated_dialogues': repeats, 'warnings': warnings, 'retry': retry}
