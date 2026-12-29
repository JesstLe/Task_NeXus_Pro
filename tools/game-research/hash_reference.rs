// Independent fixed-width forward arithmetic for validating project inverses.
// Not game code. Murmur64A follows Austin Appleby's public-domain algorithm:
// https://github.com/aappleby/smhasher/blob/master/src/MurmurHash2.cpp
use std::io::{self, Read, Write};

fn hash(kind: &str, bytes: &[u8], seed: u64) -> u64 {
    if kind == "fnv1" || kind == "fnv1a" {
        let mut v = seed;
        for b in bytes {
            v = if kind == "fnv1a" { (v ^ u64::from(*b)).wrapping_mul(1099511628211) }
                else { v.wrapping_mul(1099511628211) ^ u64::from(*b) };
        }
        return v;
    }
    assert_eq!(kind, "murmur64a");
    let p: u64 = 0xc6a4a7935bd1e995;
    let mut v = seed ^ (bytes.len() as u64).wrapping_mul(p);
    let mut chunks = bytes.chunks_exact(8);
    for c in &mut chunks {
        let mut k = u64::from_le_bytes(c.try_into().unwrap()).wrapping_mul(p);
        k ^= k >> 47;
        k = k.wrapping_mul(p);
        v = (v ^ k).wrapping_mul(p);
    }
    let tail = chunks.remainder();
    if !tail.is_empty() {
        let mut word = 0u64;
        for (i, b) in tail.iter().enumerate() { word |= u64::from(*b) << (8 * i); }
        v = (v ^ word).wrapping_mul(p);
    }
    v ^= v >> 47;
    v = v.wrapping_mul(p);
    v ^ (v >> 47)
}

fn main() {
    let kind = std::env::args().nth(1).expect("algorithm");
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let mut at = 0usize;
    let mut output = Vec::new();
    while at < input.len() {
        assert!(input.len() - at >= 12);
        let seed = u64::from_le_bytes(input[at..at + 8].try_into().unwrap());
        let length = u32::from_le_bytes(input[at + 8..at + 12].try_into().unwrap()) as usize;
        at += 12;
        assert!(length <= 4096 && length <= input.len() - at);
        output.extend_from_slice(&hash(&kind, &input[at..at + length], seed).to_le_bytes());
        at += length;
    }
    io::stdout().write_all(&output).unwrap();
}
