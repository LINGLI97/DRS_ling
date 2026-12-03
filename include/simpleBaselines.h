#pragma once
#include "algorithmWrappers.h"
namespace Algorithms {
Solution bestSinglePathNDRS(const MultipartiteSetGraph& graph);
// Both rankings use layer-parallel first-path activation and deterministic
// parallel prefix scans. Ties use node IDs and then the earliest best prefix.
// Floating summation order differs from the legacy incremental implementation.
Solution weightRankedPrefixNDRS(const MultipartiteSetGraph& graph);
Solution ratioRankedPrefixNDRS(const MultipartiteSetGraph& graph);
}
