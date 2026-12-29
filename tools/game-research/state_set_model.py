"""Offline data-equivalent state-set reconstruction; not native game code."""


def reconstruct(definitions,by_layer_short,include_references=True,exclude_after=False,use_short=True):
    base={};excluded={}
    for key,d in definitions.items():
        value=set(d["direct_states"])
        if use_short:
            for layer in d["layer_ordinals"]:
                for short in d["short_hashes"]:value.update(by_layer_short.get((layer,short),()))
        base[key]=value;excluded[key]=set(d["excluded_states"])
        if not set(d["referenced_sets"]).issubset(definitions):raise ValueError("Unresolved set reference")
    current={k:v-excluded[k] for k,v in base.items()}
    changed_passes=0
    for _ in range(len(definitions)+1):
        nxt={}
        for key,d in definitions.items():
            value=set(base[key] if exclude_after else base[key]-excluded[key])
            if include_references:
                for dependency in d["referenced_sets"]:value.update(current[dependency])
            if exclude_after:value.difference_update(excluded[key])
            nxt[key]=value
        if nxt==current:return current,{"changed_passes":changed_passes,"stability_check_pass":changed_passes+1}
        if any(not current[k].issubset(nxt[k]) for k in current):raise ValueError("Model ceased to be monotone")
        current=nxt;changed_passes+=1
    raise ValueError("Finite positive-union model did not reach a fixed point")


def compile_words(tags,positions,word_count=15):
    words=[0]*word_count
    for tag in tags:
        index=positions.get(tag)
        if index is not None:
            if not 0<=index<word_count*32:raise ValueError("Index exceeds word array")
            words[index//32]|=1<<(index%32)
    return words


def bitmap_contains(words,positions,tag):
    index=positions.get(tag)
    if index is None:return None
    if not 0<=index<len(words)*32:raise ValueError("Index exceeds word array")
    return bool(words[index//32]&(1<<(index%32)))
