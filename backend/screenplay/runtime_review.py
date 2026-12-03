"""Advisory timing estimates, not measured film duration."""
def runtime_review(blocks, planned_seconds):
    dialogue_words=sum(len(b['text'].split()) for b in blocks if b['type']=='dialogue')
    action_words=sum(len(b['text'].split()) for b in blocks if b['type']=='action')
    # Reading-time proxy only; action timing requires human review.
    return {'planned_seconds':planned_seconds,'dialogue_words':dialogue_words,'action_words':action_words,'spoken_seconds_at_130_wpm':round(dialogue_words*60/130,1),'requires_timing_review':True}
