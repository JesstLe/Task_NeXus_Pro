"""Recheck recorded source hashes and publish the exact static-analysis scope."""
from pathlib import Path
import datetime
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
GAME = Path(r"D:\Games\yjwj\Naraka\program")
ART = ROOT / "artifacts/game-research"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    probe = read(ART / "probe.json")
    action = read(ART / "combat/action-probe.json")
    structured = read(ART / "combat-structured/structured-probe.json")
    index = read(ART / "combat/index-audit.json")
    audits = [read(p) for p in sorted((ART / "combat").glob("*/block-audit.json"))]
    expected = {}

    def add(path, sha):
        path = Path(path).resolve()
        if path in expected and expected[path] != sha:
            raise ValueError("Conflicting recorded hashes for " + str(path))
        expected[path] = sha

    for f in probe["files"]:
        if f.get("sha256"):
            add(GAME / f["file"], f["sha256"])
    for f in action["files"]:
        if f.get("sha256"):
            add(GAME / f["path"], f["sha256"])
    for f in structured["files"]:
        add(f["path"], f["sha256"])
    add(index["source"], index["sha256"])
    for audit in audits:
        add(audit["source"], audit["source_sha256"])
        for node in audit["nodes"]:
            add(ART / "combat" / audit["index_record"]["bundle"].split("/")[-1] / node["name"], node["sha256"])
    native_path = ART / "native-input/summary.json"
    native = read(native_path) if native_path.exists() else None
    if native:
        for f in native["files"]:
            add(Path(native["source_root"]) / f["file"], f["sha256"])
    # Include newly investigated original files when a reference entry records
    # their full-file fingerprint. Snippet hashes belong in detail, not sha256.
    for entries_path in (ROOT / "docs/performance/reference").glob("entries-*.json"):
        for entry in read(entries_path):
            for evidence in entry.get("evidence", []):
                if evidence.get("path") and evidence.get("sha256"):
                    source = Path(evidence["path"])
                    if source.is_absolute() and source.resolve().is_relative_to(GAME):
                        add(source, evidence["sha256"])
    checked = []
    for path, sha in expected.items():
        actual = digest(path)
        if actual != sha:
            raise ValueError("Source changed: " + str(path))
        checked.append({"path": str(path), "bytes": path.stat().st_size, "sha256": sha,
                        "original_game_file": path.is_relative_to(GAME), "matched": True})
    report = {"checked_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "all_matched": True, "files": checked}
    report_path = ART / "source-verification.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = {"directory_metadata": action["inventory"],
              "initial_native_config_fingerprints": len(probe["files"]),
              "targeted_plain_file_inspections": len(action["files"]),
              "index_data_bytes": index["entry_bytes"],
              "decoded_target_bundles": [{"bundle": a["index_record"]["bundle"],
                    "source_bytes": a["source_bytes"], "decoded_bytes": a["total_decoded"],
                    "block_count": len(a["blocks"]), "file_end_exact": a["file_end_exact"]} for a in audits],
              "source_hash_recheck": {"original_game_files": sum(f["original_game_file"] for f in checked),
                    "derived_files": sum(not f["original_game_file"] for f in checked), "all_matched": True}}
    # Directory metadata is not a per-file disassembly or full payload parse.
    counts["directory_metadata"].pop("target_names", None)
    if native:
        counts["native_input_investigation"] = {
            "filename_metadata_inventory": len(native["inventory"]),
            "allowlisted_content_files": len(native["files"]),
            "scope": "PE headers/imports/exports for protected cores; bounded ordinary-plugin code paths, not full disassembly of each file"}
    xls_path = ART / "xls-format/format-summary.json"
    if xls_path.exists():
        xls = read(xls_path)
        counts["ddbl_format_recovery"] = {
            "files": [{"name": t["name"], "holdout": t["holdout"], "rows": t["total_rows"],
                       "exact_file_consumption": t["exact_file_consumption"]} for t in xls["targets"]],
            "scope": "Decoded container/row structure; does not prove business field names, consumers, or judgment windows"}
    catalog_path = ART / "battle-catalog/summary.json"
    if catalog_path.exists():
        catalog = read(catalog_path)
        analysis = read(ART / "battle-catalog/analysis.json")
        counts["additional_targeted_tables"] = {
            "files": len(catalog["targets"]),
            "container_rows": sum(t["total_rows"] for t in catalog["targets"] if t["exact_file_consumption"]),
            "full_row_grammar_rows": sum(g["exactly_parsed_rows"] for g in analysis["grammars"] if g["full_table_grammar"]),
            "animation_id_matches": analysis["animation_join_counts"]["matched"],
            "attack_hit_name_matches": analysis["attack_hit_name_counts"]["matched"],
            "fx_to_collider_name_matches_after_explicit_prefix_removal": analysis["fx_literal_counts"]["prefix_removed_collider_match"],
            "scope": "Container, byte grammar and data equality; no runtime consumer or effective judgment window proven"}
    collider_path = ART / "collider-prefabs/summary.json"
    if collider_path.exists():
        collider = read(collider_path)
        counts["collider_prefab_objects"] = {
            "bundles": len(collider["bundles"]), "root_cells": collider["parsed_root_cells"],
            "hit_collider_references": collider["hit_collider_references"], "shape_types": collider["collider_types"],
            "errors": collider["error_count"], "scope": "Actual embedded schemas and local PPtr graph; archive field mapping by data comparison, not recovered runtime consumer"}
    animation_path = ART / "collider-animation/summary.json"
    if animation_path.exists():
        animation = read(animation_path)
        counts["collider_animation_references"] = {
            "null_anim_pointers": animation["agent_anim_null"], "simple_animation_players": animation["simple_animation_players"],
            "decoded_referenced_clips": animation["decoded_clips"], "unresolved_references": len(animation["unresolved_references"]),
            "decode_errors": len(animation["clip_decode_errors"]), "scope": "Actual SimpleAnimation clip/state pointers and motion data; activation and gameplay windows not recovered"}
    projectile_path = ART / "projectile-prefabs/summary.json"
    if projectile_path.exists():
        projectile = read(projectile_path)
        coverage = read(ART / "projectile-prefabs/coverage.json")
        search = read(ART / "projectile-prefabs/consumer-search.json")
        counts["projectile_prefab_objects"] = {
            "explicit_new_bundles": len(projectile["bundles"]), "new_root_cells": projectile["parsed_root_cells"],
            "new_collider_references": projectile["hit_collider_references"], "new_shape_counts": projectile["collider_types"],
            "combined_saved_archive_configs": coverage["archive_configs"], "combined_native_name_set_equal": coverage["set_equality"],
            "combined_collider_references": coverage["collider_references"],
            "whole_selected_bundle_mono_behaviours": search["projectile_bundle_mono_behaviours"],
            "hit_names_checked_against_index_paths": search["hit_names_checked"],
            "scope": "Complete native identity set for this saved collider archive only; 381 explicit new bundles, not all game hitboxes, method bodies or runtime windows"}
    managed_path = ART / "managed-references/summary.json"
    if managed_path.exists():
        managed = read(managed_path)
        effects = read(ART / "managed-references/effect-archive.json")
        tables = read(ART / "managed-references/effect-keys/summary.json")
        counts["managed_reference_recovery"] = {
            "previously_underread_objects_restored": managed["restored_objects"],
            "registry_entries": managed["full_registry_entries"], "reference_fields": managed["reference_fields"],
            "effect_archive_records": effects["record_count"], "matched_restored_keys": effects["matched_restored_keys"],
            "additional_ddbl_files": len(tables["targets"]), "additional_container_rows": sum(t["total_rows"] for t in tables["targets"]),
            "same_logic_shock_effect_action_candidates": len(effects["action_logic_3631144_candidates"]),
            "scope": "Actual v1 reference data, named visual configuration and static candidate action links; no gameplay success or timing predicate recovered"}
    effects_path = ART / "parry-effects/summary.json"
    if effects_path.exists():
        effects = read(effects_path)
        analysis = read(ART / "parry-effects/analysis.json")
        counts["selected_parry_effect_prefabs"] = {
            "explicit_source_bundles": len(effects["source_bundles"]), "prefabs": effects["prefabs"],
            "game_objects": effects["game_objects"], "components": effects["components"],
            "effect_players": effects["component_counts"]["EffectPlayer"], "particle_systems": effects["component_counts"]["ParticleSystem"],
            "referenced_clips": len(analysis["clips"]), "stored_clip_field_references": len(analysis["clip_reference_fields"]),
            "scope": "Five actual effect subtrees and their named lifetime/particle/clip data; not successful parry, invulnerability or combat activation windows"}
    events_path = ART / "global-events/summary.json"
    if events_path.exists():
        events = read(events_path)
        counts["global_event_action_links"] = {
            "event_records": events["event_records"], "root_wire_fields": events["category_wire_fields"],
            "extension_wire_fields": events["extension_wire_fields"], "direct_action_id_occurrences": events["matched_integer_occurrences"],
            "different_referenced_action_rows": events["unique_action_ids"], "combat_keyword_comments": events["combat_comment_records"],
            "scope": "Explicit extension wire integers linked to actual DDBL rows and authoring comments; bare record separate, runtime dispatch and timing unproven"}
    states_path = ART / "state-sets/summary.json"
    if states_path.exists():
        states = read(states_path)
        counts["state_set_data_reconstruction"] = {
            "flat_state_records": states["flat_state_records"], "different_flat_state_hashes": states["distinct_flat_state_hashes"],
            "set_definitions": states["set_definitions"], "saved_membership_pairs": states["saved_membership_pairs"],
            "full_model_exact_sets": states["model_counts"]["full_model_exact_sets"],
            "indexed_set_positions": states["bitmap_positions"], "bitmap_rows_exact": states["bitmap_rows_exact"],
            "direct_motion_id_counts": states["direct_motion_id_counts"], "node_motion_id_counts": states["blend_motion_id_counts"],
            "scope": "Whole-snapshot offline data equivalence and input-configuration links; native consumer and exact gameplay timing remain unproven"}
    transitions_path = ART / "state-transitions/summary.json"
    if transitions_path.exists():
        transitions = read(transitions_path)
        counts["state_transition_data_links"] = {
            "base_records": transitions["transitions"]["base"]["records"],
            "extended_records": transitions["transitions"]["extended"]["records"],
            "base_unmatched_pairs": len(transitions["transitions"]["base"]["unmatched_records"]),
            "pair_overlap": transitions["pair_overlap"], "charge": transitions["charge"], "native": transitions["native"],
            "stereo_dodge": transitions["stereo_dodge"],
            "legacy_alias_correction": "flat f2 short_hash is a project alias; 10 actual named Tag fields match it, while 78 named state CRC occurrences match f1 only",
            "scope": "Saved field order, byte-level data and named config associations; endpoint direction, units, native consumers and combat windows remain unproven"}
    names_path = ART / "animation-names/summary.json"
    if names_path.exists():
        names = read(names_path)
        counts["animation_named_state_tag_links"] = {
            "identifier_records": names["root1_records"], "named_records": names["named_records"],
            "domain_counts": names["domain_counts"], "id_set_equalities": names["id_set_equalities"],
            "name_occurrence_counts": names["named_counts"],
            "unique_named_states": names["unique_named_states"], "unique_named_tags": names["unique_named_tags"],
            "flat_states_without_root2_name": len(names["flat_state_hashes_without_root2_name"]),
            "flat_tags_without_root2_name": len(names["flat_tag_hashes_without_root2_name"]),
            "scope": "Whole-payload name CRC, original bytes and exact ID/tag-set equality; no native reader, runtime animation selection or combat timing recovered"}
    hash_path = ART / "id-hash/summary.json"
    if hash_path.exists():
        hashes = read(hash_path)
        validation = read(ART / "id-hash/validation.json")
        counts["id_hash_candidate_exclusions"] = {
            "source_name_id_pairs": hashes["source_pairs"]["records"], "fixed_candidate_count": hashes["fixed_candidate_count"],
            "fixed_sample_records": len(hashes["sample_ordinals"]), "fixed_candidates_with_matches": hashes["fixed_positive_candidates"],
            "inverse_hypotheses": hashes["inverse_cases"], "shared_seed_fitting_cases": hashes["shared_seed_fitting_cases"],
            "independent_forward_checks": sum(x["eligible_records"] for x in validation["full_inverse_cases"]),
            "scope": "Explicit algorithm/input hypotheses rejected via mathematical inverse and independent forward checks; actual game ID generation and reader still unknown"}
    feedback_path = ART / "state-feedback/summary.json"
    if feedback_path.exists():
        feedback = read(feedback_path)
        counts["state_feedback_and_motion_correction"] = {
            "native_config_objects": feedback["objects"], "field_byte_traces": feedback["leaf_field_traces"],
            "set_link_counts": feedback["set_link_counts"], "known_set_member_counts": feedback["known_set_member_counts"],
            "effect_references": feedback["effect_references"], "effect_archive_matches": feedback["effect_archive_matches"],
            "input_feedback_joins": feedback["input_feedback_joins"], "motion_warp": feedback["warp"],
            "scope": "Actual native type-tree fields, original byte addresses and static set/sound/effect/clip associations; consumers and combat timing remain unknown"}
    core_path = ART / "core-static/summary.json"
    if core_path.exists():
        core = read(core_path)
        core_validation = read(ART / "core-static/validation.json")
        counts["core_entry_static_reaudit"] = {
            "original_pe_files": len(core["pe_files"]), "metadata_files": len(core["metadata_files"]),
            "export_address_records": sum(r["exports"] for r in core["pe_files"]),
            "file_backed_export_targets": sum(r["file_backed_exports"] for r in core["pe_files"]),
            "first_pass_candidate_blocks": sum(r["candidate_blocks"] for r in core["pe_files"]),
            "first_pass_instruction_records": sum(r["instructions"] for r in core["pe_files"]),
            "all_distinct_instruction_addresses_verified": core_validation["different_instruction_addresses"],
            "reconstructed_initial_target_rvas": core_validation["resolved_target_rvas"],
            "context_store_offset": hex(core_validation["context_store_offset"]),
            "tls_callback_records": core_validation["manual_tls_callback_checks"],
            "metadata_common_segment": core["metadata_pair"]["matching_run_from_offset20"],
            "scope": "Actual byte-addressed bootstrap and version-specific symbolic data-flow projection, not gameplay method/metadata reader recovery or runtime execution"}
    context_path = ART / "core-context/summary.json"
    if context_path.exists():
        context = read(context_path)
        context_validation = read(ART / "core-context/validation.json")
        counts["core_context_transport_projection"] = {
            "new_transports": context["new_transport_steps"], "total_frame_writes_with_prior": context["total_frame_writes_with_prior"],
            "native_initial_save_pushes": context["native_initial_save_pushes"], "saved_sources_with_entry_return_and_seed": context["known_saved_stack_sources"],
            "different_handler_roots": context["distinct_handler_roots_inspected"], "supported_handler_roots": context["supported_handler_roots"],
            "different_instruction_addresses_this_batch_with_prior_overlap": context_validation["different_native_instruction_addresses_with_prior"],
            "live_write_spans": context_validation["live_write_span_checks"], "relative_edges": context_validation["relative_transfer_checks"],
            "synthetic_width_cases": context_validation["synthetic_width_cases"], "synthetic_negative_fixtures": len(context_validation["negative_recognition_fixtures"]),
            "unproven_frontier": context["frontier"],
            "scope": "Conditional file-byte algebra and symbolic saved-value transport only, not DLL execution/emulation, runtime reachability, full VM semantics or gameplay method recovery"}
    stack_path = ART / "core-stack/summary.json"
    if stack_path.exists():
        stack = read(stack_path)
        stack_validation = read(ART / "core-stack/validation.json")
        counts["core_stack_value_projection"] = {
            "new_projected_steps": stack["new_projected_steps"], "recipe_counts": stack["recipe_counts"],
            "different_handler_roots": stack["different_handler_roots"], "supported_handler_roots": stack["supported_handler_roots"],
            "different_instruction_addresses_this_batch_including_overlap_and_unselected": stack_validation["different_native_instruction_addresses"],
            "relative_edge_records": stack_validation["relative_edge_checks_including_unselected_candidates"],
            "live_write_spans": stack_validation["live_write_span_checks"], "retained_flags_spans": stack_validation["retained_flags_span_checks"],
            "conditional_branch_proofs": stack_validation["conditional_branch_proofs"], "independent_address_samples": stack_validation["independent_branch_address_samples"],
            "abstract_qword_stores": stack_validation["abstract_qword_stores"], "indirect_stack_destinations": stack_validation["indirect_stack_destinations"],
            "synthetic_formula_cases": stack_validation["synthetic_formula_cases"], "synthetic_negative_fixtures": len(stack_validation["synthetic_negative_recognition_fixtures"]),
            "unproven_frontier": stack["frontier"],
            "scope": "Guarded file-byte algebra and symbolic stack-address provenance only; assumes normal completion and no address wrap. No host memory accesses, native emulation, gameplay methods or runtime reachability proof"}
    logic_path = ART / "core-logic/summary.json"
    if logic_path.exists():
        logic = read(logic_path)
        logic_validation = read(ART / "core-logic/validation.json")
        counts["core_logic_and_byte_range_projection"] = {
            "new_projected_steps": logic["projected_steps"], "recipe_counts": logic["recipe_counts"],
            "different_handler_roots": logic["different_handler_roots"], "supported_handler_roots": logic["supported_handler_roots"],
            "different_instruction_addresses_this_batch_with_overlap_and_unselected": logic_validation["different_native_instruction_addresses"],
            "relative_edge_records": logic_validation["relative_edge_records"], "live_write_spans": logic_validation["live_write_span_checks"],
            "retained_flags_spans": logic_validation["retained_flags_span_checks"], "store_width_counts_bytes": logic["store_width_counts"],
            "memory_format": logic["memory_format"], "cursor_identity": logic_validation["cursor_identity"],
            "synthetic_byte_shadow_environments": logic_validation["byte_shadow_environments"], "byte_shadow_store_checks": logic_validation["byte_shadow_store_checks"],
            "synthetic_formula_cases": logic_validation["synthetic_formula_cases"], "synthetic_algebra_cases": logic_validation["synthetic_algebra_cases"],
            "synthetic_partial_memory_read_checks": logic_validation["synthetic_partial_memory_read_checks"], "synthetic_negative_fixtures": len(logic_validation["synthetic_negative_fixtures"]),
            "unproven_frontier": logic["frontier"],
            "scope": "Pure bitvector identities and exact symbolic byte ranges for reviewed native slices; no native execution/emulation, host memory access, full VM, metadata or gameplay method recovery"}
    flag_path = ART / "core-flags/summary.json"
    if flag_path.exists():
        flags = read(flag_path)
        flag_validation = read(ART / "core-flags/validation.json")
        flag_audit = read(ART / "core-flags/predicate-boundary.json")
        counts["core_status_bits_and_frame_boundary"] = {
            "new_projected_steps": flags["projected_steps"], "recipe_counts": flags["recipe_counts"],
            "different_handler_roots": flags["different_handler_roots"],
            "different_instruction_addresses_with_overlap_and_candidates": flag_validation["different_native_instruction_addresses"],
            "relative_edge_records_including_conditional_next_root": flag_validation["relative_edge_records"],
            "live_write_spans": flag_validation["live_write_span_checks"], "retained_flags_spans": flag_validation["retained_flags_span_checks"],
            "store_width_counts_bytes": flags["store_width_counts"],
            "predicate": flag_audit["predicate"]["equivalent_boolean"], "predicate_input": "low32 snapshot(rdx@0x197c549a), meaning unknown",
            "alignment_cases": flag_validation["alignment_cases"], "conditional_frame_copy_bytes": 256,
            "synthetic_byte_shadow_store_checks": flag_validation["byte_shadow_store_checks"],
            "synthetic_formula_cases": flag_validation["independent_formula_cases"], "synthetic_predicate_algebra_cases": flag_validation["algebra_and_predicate_cases"],
            "synthetic_arbitrary_flags_cases": flag_validation["arbitrary_flags_mask_cases"],
            "synthetic_partial_read_checks": flag_validation["partial_memory_read_checks"], "synthetic_sparse_copy_cases": flag_validation["sparse_overlap_copy_cases"],
            "synthetic_negative_fixtures": len(flag_validation["negative_fixtures"]),
            "trace_frontier": flags["frontier"], "separate_conditional_next_state": flag_audit["boundary"]["conditional_next_state"],
            "scope": "Static flag provenance and alignment split; positive-frame copy excludes transient negative slots. No full native state, instruction execution/emulation, ABI parameter identification, gameplay consumer or timing proof"}
    geometry_path = ART / "core-geometry/summary.json"
    if geometry_path.exists():
        geometry = read(geometry_path)
        geometry_validation = read(ART / "core-geometry/validation.json")
        counts["core_frame_geometry_and_source_switch"] = {
            "alignment_cases": len(geometry["cases"]), "steps_per_case": geometry_validation["steps_per_case"],
            "total_conditional_step_instances": geometry["total_case_steps"],
            "total_conditional_repairs": geometry["total_conditional_repairs"],
            "different_reached_handler_roots": geometry["different_handler_roots"],
            "conditional_next_root_graphs": len(geometry["conditional_target_graphs"]),
            "different_native_addresses_with_overlap_and_candidates": geometry_validation["different_native_instruction_addresses"],
            "relative_edge_records": geometry_validation["relative_edge_records"], "live_write_spans": geometry_validation["live_write_span_checks"],
            "retained_flags_spans": geometry_validation["retained_flags_span_checks"],
            "repair_step_histogram": geometry_validation["repair_step_histogram"],
            "synthetic_shadow_store_checks": geometry_validation["shadow_store_checks"],
            "synthetic_path_copy_checks": geometry_validation["actual_path_copy_checks"],
            "synthetic_alignment_checks": geometry_validation["alignment_branch_checks"],
            "synthetic_pointer_delta_checks": geometry_validation["source_pointer_delta_checks"],
            "synthetic_sparse_copy_fixtures": geometry_validation["sparse_copy_fixture_cases"],
            "synthetic_negative_fixtures": len(geometry_validation["negative_fixtures"]),
            "conditional_successor_cases": geometry_validation["conditional_successor_cases"],
            "final_frames": [{"S_mod16": c["S_mod16"], "frame_offset_from_S": c["final_frame_offset_from_S"]} for c in geometry["cases"]],
            "source_switch_alternatives": [{"X_condition": a["X_condition"], "preferred_pointer_va": a["preferred_pointer_va"], "state": a["state"]} for a in geometry["cases"][0]["frontier"]["alternatives"]],
            "scope": "16 independent alignment classes and two Boolean source alternatives; conditional pure integer/physical-byte projections, not complete machine state, ABI identity or gameplay/window recovery"}
    branches_path = ART / "core-branches/summary.json"
    if branches_path.exists():
        branches = read(branches_path)
        branch_validation = read(ART / "core-branches/validation.json")
        counts["conditional_source_streams_and_register_layouts"] = {
            "conditional_cases": branch_validation["case_count"], "steps_per_case": branch_validation["steps_per_case"],
            "conditional_step_instances": branch_validation["conditional_step_instances"],
            "recipe_counts_case_instances": branch_validation["recipe_counts_case_instances"],
            "different_reached_handler_roots": branches["different_handler_roots"],
            "different_native_addresses_with_overlap_and_next_candidates": branch_validation["different_native_instruction_addresses"],
            "relative_edge_records": branch_validation["relative_edge_records"], "live_write_spans": branch_validation["live_write_span_checks"],
            "retained_flags_spans": branch_validation["retained_flags_span_checks"], "whole_fixed_profile_instruction_checks": branch_validation["whole_fixed_profile_instruction_checks"],
            "synthetic_initial_cell_refinements": branch_validation["initial_narrowed_cell_checks"],
            "synthetic_shadow_stores": branch_validation["shadow_store_checks"], "synthetic_shadow_reads": branch_validation["shadow_value_reads"],
            "synthetic_layout_checks": branch_validation["layout_transition_checks"], "synthetic_bit_refinements": branch_validation["refinement_fixture_checks"],
            "synthetic_layout_formula_boundaries": branch_validation["layout_formula_boundary_checks"],
            "synthetic_negative_fixtures": len(branch_validation["negative_fixtures"]),
            "next_layouts": [{"boolean_value": c["boolean_value"], "contract": c["frontier"]["next_contract"]} for c in branches["cases"] if c["S_mod16"] == 0],
            "scope": "Both X classes and16 frame residues retained. Partial flags constraints and two new source/stack/dispatch layouts; not a complete VM/machine state, ABI identity, gameplay consumer or timing proof"}
    layouts_path = ART / "core-layouts/summary.json"
    if layouts_path.exists():
        layouts = read(layouts_path)
        layout_validation = read(ART / "core-layouts/validation.json")
        assert layout_validation["passed"] and layout_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_layout_transports.py")
        for item in layouts["helper_hashes"]+layouts["dependencies"]+layout_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in layout_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_new_layout_continuations"] = {k: val for k, val in layout_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures")}
        counts["core_new_layout_continuations"]["negative_fixture_count"] = len(layout_validation["synthetic_negative_fixtures"])
        counts["core_new_layout_continuations"]["scope"] = "63 reverse/28 forward steps per16 geometries; terminal RDI/R11/R9 switch projected separately, forward uncommitted .vmp0 read has no original bytes. No gameplay methods or windows recovered."
    follow_path = ART / "core-follow/summary.json"
    if follow_path.exists():
        follow = read(follow_path)
        follow_validation = read(ART / "core-follow/validation.json")
        assert follow_validation["passed"] and follow_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_conditional_follow.py")
        for item in follow["helper_hashes"]+follow["dependencies"]+follow_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in follow_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_conditional_opaque_follow"] = {k: val for k, val in follow_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures")}
        counts["core_conditional_opaque_follow"]["negative_fixture_count"] = len(follow_validation["synthetic_negative_fixtures"])
        counts["core_conditional_opaque_follow"]["scope"] = "97 RDI-source/11 forward steps per16 geometries. Single-read unknown U under normal completion, two NORs restore U with distinct ZF. No real U, gameplay methods or windows acquired."
    mixed_path = ART / "core-mixed/summary.json"
    if mixed_path.exists():
        mixed = read(mixed_path)
        mixed_validation = read(ART / "core-mixed/validation.json")
        assert mixed_validation["passed"] and mixed_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_mixed_width.py")
        for item in mixed["helper_hashes"]+mixed["dependencies"]+mixed_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in mixed_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_mixed_width_follow"] = {k: val for k, val in mixed_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "frame_geometry_instances", "conditional_boundary_sources")}
        counts["core_mixed_width_follow"]["negative_fixture_count"] = len(mixed_validation["synthetic_negative_fixtures"])
        counts["core_mixed_width_follow"]["scope"] = "91 RDI-source/59 forward steps per16 geometries. WORD/byte count/ZF predicate, two conditional encoded sources, literal29 lower frame copy. No actual U, new gameplay methods or timing windows."
    source_forks_path = ART / "core-source-forks/summary.json"
    if source_forks_path.exists():
        source_forks = read(source_forks_path)
        source_forks_validation = read(ART / "core-source-forks/validation.json")
        assert source_forks_validation["passed"] and source_forks_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_source_forks.py")
        for item in source_forks["helper_hashes"]+source_forks["dependencies"]+source_forks_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in source_forks_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_conditional_source_forks"] = {k: val for k, val in source_forks_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "next_contracts")}
        counts["core_conditional_source_forks"]["negative_fixture_count"] = len(source_forks_validation["synthetic_negative_fixtures"])
        counts["core_conditional_source_forks"]["scope"] = "48 conditional switches, 20 R10-forward/44 forward following steps per case. Exact Boolean extraction refinement only; U and complete flags remain unknown. No gameplay methods, timing windows or runtime game data recovered."
    layout_chain_path = ART / "core-layout-chain/summary.json"
    if layout_chain_path.exists():
        layout_chain = read(layout_chain_path)
        layout_chain_validation = read(ART / "core-layout-chain/validation.json")
        assert layout_chain_validation["passed"] and layout_chain_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_layout_chain.py")
        for item in layout_chain["helper_hashes"]+layout_chain["dependencies"]+layout_chain_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in layout_chain_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_reverse_layout_chain"] = {k: val for k, val in layout_chain_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "synthetic_repair_geometry")}
        counts["core_reverse_layout_chain"]["negative_fixture_count"] = len(layout_chain_validation["synthetic_negative_fixtures"])
        counts["core_reverse_layout_chain"]["scope"] = "48 natural conditional cases, 32 switches, R10 6/reverse29/RDI73 following steps. Separate16 synthetic repair fixtures; no natural false-branch visit. No actual U, gameplay functions/windows or runtime performance proof."
    dword_read_path = ART / "core-dword-read/summary.json"
    if dword_read_path.exists():
        dword_read = read(dword_read_path)
        dword_read_validation = read(ART / "core-dword-read/validation.json")
        assert dword_read_validation["passed"] and dword_read_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_dword_read.py")
        for item in dword_read["helper_hashes"]+dword_read["dependencies"]+dword_read_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in dword_read_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_dword_read_follow"] = {k: val for k, val in dword_read_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "synthetic_alias_examples")}
        counts["core_dword_read_follow"]["negative_fixture_count"] = len(dword_read_validation["synthetic_negative_fixtures"])
        counts["core_dword_read_follow"]["scope"] = "48 conditional cases, 24 R10/5 reverse/10 RDI steps. New32bit read V at U+0x118 keeps known pre-read stack-byte aliases; neither U/V nor read success observed. No gameplay method/window or performance proof."
    add32_path = ART / "core-add32/summary.json"
    if add32_path.exists():
        add32 = read(add32_path)
        add32_validation = read(ART / "core-add32/validation.json")
        assert add32_validation["passed"] and add32_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_add32.py")
        for item in add32["helper_hashes"]+add32["dependencies"]+add32_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in add32_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_add32_follow"] = {k: val for k, val in add32_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "synthetic_alias_examples")}
        counts["core_add32_follow"]["negative_fixture_count"] = len(add32_validation["synthetic_negative_fixtures"])
        counts["core_add32_follow"]["scope"] = "48 conditional cases, 16 source resets and544 following steps. Retained V byte aliases; ADD32/NAND32 saved ZF equals V==1, no proved later gameplay/control consumer. No U/V acquisition, gameplay window or performance proof."
    entry_role_path = ART / "core-entry-role/summary.json"
    if entry_role_path.exists():
        entry_role = read(entry_role_path)
        entry_role_validation = read(ART / "core-entry-role/validation.json")
        assert entry_role_validation["passed"] and entry_role_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_entry_role.py")
        for item in entry_role["helper_hashes"]+entry_role["dependencies"]+entry_role_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in entry_role_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_conditional_loader_entry_role"] = {k: val for k, val in entry_role_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures")}
        counts["core_conditional_loader_entry_role"]["negative_fixture_count"] = len(entry_role_validation["synthetic_negative_fixtures"])
        counts["core_conditional_loader_entry_role"]["scope"] = "61 raw entry-prefix instructions. Standard Windows loader/x64 ABI conditions bind X to fdwReason and S mod16=0. Seven prepared contexts preserve U/V/read aliases; zero new trace steps. Frozen48 general states remain. Main DLL 503 EAT slots,502 nonzero targets,one null slot;1777 was six-PE aggregate. No gameplay method/window or performance proof."
    loader_follow_path = ART / "core-loader-follow/summary.json"
    if loader_follow_path.exists():
        loader_follow = read(loader_follow_path)
        loader_follow_validation = read(ART / "core-loader-follow/validation.json")
        assert loader_follow_validation["passed"] and loader_follow_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_follow.py")
        for item in loader_follow["helper_hashes"]+loader_follow["dependencies"]+loader_follow_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_follow_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_conditional_loader_follow"] = {k: val for k, val in loader_follow_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "frontiers")}
        counts["core_conditional_loader_follow"]["negative_fixture_count"] = len(loader_follow_validation["synthetic_negative_fixtures"])
        counts["core_conditional_loader_follow"]["scope"] = "Seven conditional loader states continued100 instances:85 attach,3 each nonzero-U,2 each zero-U. DWORD V-1 transport, NOR32 notification value, one fixed source reset.2442 native addresses include old overlap/next candidates; no new external read, gameplay method/window or performance proof."
    loader_consumers_path = ART / "core-loader-consumers/summary.json"
    if loader_consumers_path.exists():
        loader_consumers = read(loader_consumers_path)
        loader_consumers_validation = read(ART / "core-loader-consumers/validation.json")
        assert loader_consumers_validation["passed"] and loader_consumers_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_consumers.py")
        for item in loader_consumers["helper_hashes"]+loader_consumers["dependencies"]+loader_consumers_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_consumers_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_value_consumers"] = {k: val for k, val in loader_consumers_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "frontiers", "read_origin_audit", "flags_mask_audit")}
        counts["core_loader_value_consumers"]["negative_fixture_count"] = len(loader_consumers_validation["synthetic_negative_fixtures"])
        counts["core_loader_value_consumers"]["scope"] = "Seven conditional loader states continued85 instances:7 attach,7 each nonzero-U,19 each zero-U. S+88 low DWORD read provenance, exact4B frame stores, old ADD flags mask0x815 and complementary NOR32 flags merge. No new external read or proof of live flags restoration, gameplay methods/windows or performance."
    loader_bits_path = ART / "core-loader-bits/summary.json"
    if loader_bits_path.exists():
        loader_bits = read(loader_bits_path)
        loader_bits_validation = read(ART / "core-loader-bits/validation.json")
        assert loader_bits_validation["passed"] and loader_bits_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_bits.py")
        for item in loader_bits["helper_hashes"]+loader_bits["dependencies"]+loader_bits_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_bits_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_bit_consumers"] = {k: val for k, val in loader_bits_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "frontiers", "bit_consumer_audit")}
        counts["core_loader_bit_consumers"]["negative_fixture_count"] = len(loader_bits_validation["synthetic_negative_fixtures"])
        counts["core_loader_bit_consumers"]["scope"] = "Seven conditional loader states continued119 instances:11 attach,9 each nonzero-U,27 each zero-U. Image-base complement roundtrip; ADD32/NAND32 flag mask merge; exact WORD6/byte count/SHR and inverse-ZF selection fragments. SS reads stay in saved bytes. No completed new source selection, live flag restoration, gameplay methods/windows or performance proof."
    loader_masks_path = ART / "core-loader-masks/summary.json"
    if loader_masks_path.exists():
        loader_masks = read(loader_masks_path)
        loader_masks_validation = read(ART / "core-loader-masks/validation.json")
        assert loader_masks_validation["passed"] and loader_masks_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_masks.py")
        for item in loader_masks["helper_hashes"]+loader_masks["dependencies"]+loader_masks_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_masks_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_mask_consumers"] = {k: val for k, val in loader_masks_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "frontiers", "mask_consumer_audit", "synthetic_repair_geometry")}
        counts["core_loader_mask_consumers"]["shape_negative_fixture_count"] = len(loader_masks_validation["synthetic_negative_fixtures"])
        counts["core_loader_mask_consumers"]["return_negative_fixture_count"] = len(loader_masks_validation["return_boundary_audit"]["negative_fixtures"])
        counts["core_loader_mask_consumers"]["negative_fixture_count"] = counts["core_loader_mask_consumers"]["shape_negative_fixture_count"] + counts["core_loader_mask_consumers"]["return_negative_fixture_count"]
        counts["core_loader_mask_consumers"]["scope"] = "Seven conditional loader continuations. Literal mask combination reaches a fixed RDI source-reset profile; inverse notification-ZF refinement retains full definitions and U/V aliases. Reverse WORD/SHR consumers and strict saved QWORD writes are separately reviewed. Three synthetic key-frame repair geometries are separate from natural paths. No actual DLL execution, gameplay methods/windows or performance proof."
    loader_resume_path = ART / "core-loader-resume/summary.json"
    if loader_resume_path.exists():
        loader_resume = read(loader_resume_path)
        loader_resume_validation = read(ART / "core-loader-resume/validation.json")
        assert loader_resume_validation["passed"] and loader_resume_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_resume.py")
        for item in loader_resume["helper_hashes"]+loader_resume["dependencies"]+loader_resume_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_resume_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_conditional_resume"] = {k: val for k, val in loader_resume_validation.items() if k not in ("outputs_sha256", "independent_helpers", "synthetic_negative_fixtures", "frontiers", "domain_partition_audit", "alias_environment_audit", "predicate_refinement_audit", "source_switch_audit", "jmp_read32_audit")}
        counts["core_loader_conditional_resume"]["negative_fixture_count"] = len(loader_resume_validation["synthetic_negative_fixtures"])
        counts["core_loader_conditional_resume"]["scope"] = "Seven parent contexts partition into eight active states and two carried audited returns. V==1/V!=1 refinement retains full definitions and read-before byte aliases; incompatible mathematical samples are rejected. Seven fixed source-prefix instances are separate from 405 named-effect steps. R10 reverse uses RDI key/RSI target, distinct from R10 forward. No native execution, new external snapshot, gameplay methods/windows or performance proof."
    loader_handoff_path = ART / "core-loader-handoff/summary.json"
    if loader_handoff_path.exists():
        loader_handoff = read(loader_handoff_path)
        loader_handoff_validation = read(ART / "core-loader-handoff/validation.json")
        assert loader_handoff_validation["passed"] and loader_handoff_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_handoff.py")
        for item in loader_handoff["helper_hashes"]+loader_handoff["dependencies"]+loader_handoff_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_handoff_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_layout_handoff"] = {k: val for k, val in loader_handoff_validation.items() if not isinstance(val, (dict, list)) or k in ("formula_case_counts", "recipe_case_counts", "known_stack_alias_byte_counts")}
        counts["core_loader_layout_handoff"]["negative_fixture_count"] = len(loader_handoff_validation["synthetic_negative_fixtures"])
        counts["core_loader_layout_handoff"]["scope"] = "Eight inherited V partitions continue through six fixed source/layout prefixes and 726 named-effect steps; two prior return reports are carried separately. One exact SS-QWORD BSWAP/XADD dead interval and one classic cursor-push are newly adapted. Full U/V, flags definitions and read-before aliases remain. Next restore/RET and source-pointer candidates are not submitted; no native execution, gameplay windows or performance proof."
    loader_exit_path = ART / "core-loader-exit/summary.json"
    if loader_exit_path.exists():
        loader_exit = read(loader_exit_path)
        loader_exit_validation = read(ART / "core-loader-exit/validation.json")
        assert loader_exit_validation["passed"] and loader_exit_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_exit.py")
        for item in loader_exit["helper_hashes"]+loader_exit["dependencies"]+loader_exit_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_exit_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_native_handoff"] = {k: val for k, val in loader_exit_validation.items() if not isinstance(val, (dict, list)) or k in ("formula_case_counts", "recipe_case_counts", "known_stack_alias_byte_counts")}
        counts["core_loader_native_handoff"]["shape_negative_fixture_count"] = len(loader_exit_validation["synthetic_negative_fixtures"])
        counts["core_loader_native_handoff"]["native_negative_fixture_count"] = len(loader_exit_validation["native_negative_fixtures"])
        counts["core_loader_native_handoff"]["negative_fixture_count"] = counts["core_loader_native_handoff"]["shape_negative_fixture_count"] + counts["core_loader_native_handoff"]["native_negative_fixture_count"]
        counts["core_loader_native_handoff"]["scope"] = "Five continued states, 268 named effects, one fixed RSI source prefix, three separate 40-instruction native handoff audits and two carried earlier returns. Case-specific notification inverse-ZF refinement retains full flags, U/V and read-before aliases. The new native RET consumes S+64, points symbolically to image RVA0x96a854, and has post-RSP S+72 rather than original entry-RSP S+152. Its target has no raw file bytes; no target instructions, native execution, gameplay windows or performance proof are claimed."
    loader_callbacks_path = ART / "core-loader-callbacks/summary.json"
    if loader_callbacks_path.exists():
        loader_callbacks = read(loader_callbacks_path)
        loader_callbacks_validation = read(ART / "core-loader-callbacks/validation.json")
        assert loader_callbacks_validation["passed"] and loader_callbacks_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_callbacks.py")
        for item in loader_callbacks["helper_hashes"]+loader_callbacks["dependencies"]+loader_callbacks_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_callbacks_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_callback_returns"] = {k: val for k, val in loader_callbacks_validation.items() if not isinstance(val, (dict, list)) or k in ("formula_case_counts", "recipe_case_counts", "known_stack_alias_byte_counts")}
        counts["core_loader_callback_returns"]["shape_negative_fixture_count"] = len(loader_callbacks_validation["synthetic_negative_fixtures"])
        counts["core_loader_callback_returns"]["callback_negative_fixture_count"] = len(loader_callbacks_validation["callback_negative_fixtures"])
        counts["core_loader_callback_returns"]["negative_fixture_count"] = counts["core_loader_callback_returns"]["shape_negative_fixture_count"] + counts["core_loader_callback_returns"]["callback_negative_fixture_count"]
        counts["core_loader_callback_returns"]["scope"] = "Five parent states become three continuations and two nonzero-U callback return audits; three older image handoffs and two older returns remain carried. 66 natural named effects, one reused 38-instruction source prefix and two separate synthetic DWORD geometry fixtures. New frame geometry reserves four bytes rather than eight; boundary fixtures distinguish true and equal/false without committing unreviewed repair. U64 nonzero does not prove nonzero BOOL32; caller RET slots remain unknown. No native execution or gameplay-window/performance claim."
    loader_stream_path = ART / "core-loader-streams/summary.json"
    if loader_stream_path.exists():
        loader_stream = read(loader_stream_path)
        loader_stream_validation = read(ART / "core-loader-streams/validation.json")
        assert loader_stream_validation["passed"] and loader_stream_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_stream.py")
        for item in loader_stream["helper_hashes"]+loader_stream["dependencies"]+loader_stream_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_stream_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_ordered_stream"] = {k: val for k, val in loader_stream_validation.items() if not isinstance(val, (dict, list)) or k == "formula_case_counts"}
        controls = loader_stream_validation["registry_controls"]
        assert controls["passed"]
        counts["core_loader_ordered_stream"]["schema_negative_fixture_count"] = len(loader_stream_validation["schema_negative_fixtures"])
        counts["core_loader_ordered_stream"]["shape_negative_fixture_count"] = len(loader_stream_validation["shape_negative_fixtures"])
        for key in ("registered_profiles", "positive_preparations", "same_mode_positive_preparations", "producer_rejections", "registry_rejections", "dispatcher_rejections"):
            counts["core_loader_ordered_stream"]["synthetic_registry_"+key] = controls[key]
        counts["core_loader_ordered_stream"]["synthetic_registry_output_oracle_rejections"] = len(controls["oracle_negative_fixtures"])
        counts["core_loader_ordered_stream"]["scope"] = "Schema2 ordered events retain initial and final modes, with ordinary steps and five fixed-profile source handoffs separately counted. Three natural cases commit 34 ordinary effects plus one handoff; one unchanged validated ancestor is replayed separately as 93 ordinary effects plus two handoffs. Seven older boundaries are hash-carried. Pure-preparation registry controls are synthetic, output-oracle rejections are not producer rejections, and event-bound/failure0commit fixtures are separate. No native instruction interpreter, process-memory access, gameplay window or performance proof."
    loader_logic_path = ART / "core-loader-logic/summary.json"
    if loader_logic_path.exists():
        loader_logic = read(loader_logic_path)
        loader_logic_validation = read(ART / "core-loader-logic/validation.json")
        assert loader_logic_validation["passed"] and loader_logic_validation["validator_sha256"] == digest(ROOT / "tools/game-research/validate_loader_logic.py")
        for item in loader_logic["helper_hashes"] + loader_logic["dependencies"] + loader_logic_validation["independent_helpers"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        for path, expected in loader_logic_validation["outputs_sha256"].items():
            assert digest(ROOT / path) == expected
        counts["core_loader_mixed_logic_and_saved_write"] = {
            k: val for k, val in loader_logic_validation.items()
            if not isinstance(val, (dict, list)) or k == "formula_case_counts"}
        for key in ("shape_negative_fixtures", "schema_negative_fixtures", "output_oracle_negative_fixtures", "synthetic_stop_controls"):
            counts["core_loader_mixed_logic_and_saved_write"][key + "_count"] = len(loader_logic_validation[key])
        counts["core_loader_mixed_logic_and_saved_write"]["scope"] = "Three unchanged conditional continuations and seven hash-carried boundaries. Four fixed original profiles connect ADD64, NAND32, an S-relative QWORD write and ADD32; DWORD results and QWORD flags remain distinct. Synthetic false-geometry and unavailable-pointer stops preserve state, mode, memory and definitions. Output-oracle failures are separate from producer recognizer rejections. No game execution, recovered combat function, window or performance claim."
    input_leads_path = ART / "input-consumer-leads/summary.json"
    if input_leads_path.exists():
        input_leads = read(input_leads_path)
        assert input_leads["passed"] and input_leads["probe_sha256"] == digest(ROOT / "tools/game-research/input_consumer_leads_probe.py")
        manifest_path = ROOT / input_leads["input_manifest"]["path"]
        assert digest(manifest_path) == input_leads["input_manifest"]["sha256"]
        inputs = read(manifest_path)["inputs"]
        assert len(inputs) == input_leads["input_manifest"]["count"]
        for item in inputs:
            assert digest(ROOT / item["path"]) == item["sha256"]
        assert all(check["passed"] for check in input_leads["checks"])
        counts["input_consumer_data_leads"] = {
            "configs": len(input_leads["configs"]), "checks": len(input_leads["checks"]),
            "existing_input_hashes": len(inputs), "event_ordinal": input_leads["event"]["ordinal"],
            "event_action_logic_chains": len(input_leads["event"]["chains"]),
            "consumer_metadata_objects": len(input_leads["named_consumer_metadata"]),
            "scope": "Existing ordinary CAB data independently re-read: three config objects, actual MonoScript targets and exact AssetBundle keys, plus event28 to three Action rows and three ID-only Logic rows. Existing exported-tree PPtr negatives exclude unparsed bodies. The existing-input manifest is not a count of newly decoded game files or functions. No actual config consumer, ID dispatcher or gameplay decision window recovered."}
    input_native_path = ART / "input-consumer-native/summary.json"
    if input_native_path.exists():
        input_native = read(input_native_path)
        assert input_native["passed"] and input_native["probe_sha256"] == digest(ROOT / "tools/game-research/input_consumer_native_probe.py")
        manifest_path = ROOT / input_native["input_manifest"]["path"]
        assert digest(manifest_path) == input_native["input_manifest"]["sha256"]
        inputs = read(manifest_path)["inputs"]
        assert len(inputs) == input_native["input_manifest"]["count"]
        for item in inputs:
            assert digest(ROOT / item["path"]) == item["sha256"]
        counts["input_consumer_native_exact_keys"] = {
            **input_native["counts"],
            "scope": "Exactly three unchanged disk PEs and six exact type/resource keys in UTF8/UTF16LE. Byte occurrences and actual native loading callers are separate; absent exact strings do not exclude hashed, indirect or virtual-only consumers."}
    rea_path = ART / "rea/summary.json"
    if rea_path.exists():
        rea = read(rea_path)
        assert rea["acceptance_passed"] and digest(ROOT / rea["probe"]["path"]) == rea["probe"]["sha256"]
        for item in rea["evidence"]:
            assert digest(ROOT / item["path"]) == item["sha256"]
        counts["rea_static_tool_crosscheck"] = {
            "commit": rea["upstream"]["commit"], "released_package": rea["released_package"]["version"],
            "source_component_controls": rea["controls"], "game_metadata_files_checked": len(rea["game_inputs"]),
            "game_metadata_decoded": rea["decoded_game_metadata"],
            "scope": "Pinned source-parser component only; 6.7.0 CLI command missing, Ghidra unconfigured. Header rejections do not identify a cipher or recover gameplay methods."}
    directory_path = ART / "cab-directories/summary.json"
    if directory_path.exists():
        directory = read(directory_path)
        counts["additional_bundle_metadata_only"] = {
            "candidate_index_records": directory["index_records"], "inspected_header_directory_records": directory["inspected_records"],
            "bytes_read_on_valid_metadata": directory["source_bytes_read_on_valid_metadata"], "target_cabs_found": len(directory["found"]),
            "scope": "Header/directory inspection only; these reads are not counted as full source hashes or full payload extraction"}
    entry = {"id": "chain-coverage", "title": "扫描范围、已恢复内容与未恢复代码", "kind": "research_map",
        "module": "研究总览", "status": "observed",
        "summary": "本轮采用目录/索引扫描后定向深入。没有逐文件反汇编全安装目录，没有恢复完整游戏源码。配置字段、类型定位与函数级反汇编分别计数，不能互相替代。",
        "code": [{"language": "json", "label": "由本地已保存审计记录汇总的实际覆盖；文件数不是已反编译函数数",
                  "sourceKind": "raw_excerpt", "content": json.dumps(counts, ensure_ascii=False, indent=2)}],
        "relations": [{"label": "全链路路线", "target": "chain-overview", "note": "框架覆盖不等于每条执行边已恢复。"},
                      {"label": "实际函数级反汇编", "target": "reflex-set-sleep-mode", "note": "Reflex 插件局部函数。"},
                      {"label": "声音接口反汇编", "target": "audio-postevent-chain", "note": "普通 AkSoundEngine 插件局部链；游戏调用者未恢复。"},
                      {"label": "动作表恢复", "target": "xls-ddbl-container", "note": "周期转换、DDBL 容器与行记录；不等于执行逻辑恢复。"},
                      {"label": "新增表与碰撞数据链", "target": "catalog-hit-collider-join", "note": "攻击名、命中名、碰撞名的数据关联；实际执行关系待恢复。"},
                      {"label": "碰撞对象与几何字段", "target": "collider-wire-geometry", "note": "8,260个实际预制体的字段/引用与归档对应；激活窗口未知。"},
                      {"label": "碰撞动画引用", "target": "anim-simple-animation", "note": "660个实际SimpleAnimation及120个片段；没有从曲线长度推判定窗口。"},
                      {"label": "投射物对象补齐", "target": "projectile-coverage", "note": "新增381个实际Cell，两批名称集合闭合固定8641条归档；并非所有游戏碰撞体。"},
                      {"label": "托管引用与振刀表现", "target": "shock-action-data-chain", "note": "3个原先读取不足的对象完整恢复；5条红光动作的数据关联不等于判定或调用链。"},
                      {"label": "真实红光/架刀效果对象", "target": "parry-effect-scope", "note": "7个键连接5个实际预制体，播放器/粒子/片段时间域分开；不是判定窗口。"},
                      {"label": "全局事件到动作行", "target": "global-event-action-links", "note": "6120处明确扩展字段整数连接3474个Action ID，带备注佐证；未恢复实际调用。"},
                      {"label": "状态集合重建与输入字段", "target": "state-set-reconstruction", "note": "2327集合/683610关系全量一致；位图与44状态输入guard仍只属静态数据证据。"},
                      {"label": "状态转换与具名配置", "target": "transition-archive-scope", "note": "115458条保存记录、78次具名状态CRC与282姿态clip连接；匿名字段方向和时间单位仍缺。"},
                      {"label": "动画名字与两组ID", "target": "animation-name-scope", "note": "37518具名记录及89352次状态/标签CRC；零字段ID组与flat引用严格相等，非零组与生成表匹配项严格相等。"},
                      {"label": "64位ID算法候选排除", "target": "id-hash-candidate-scope", "note": "154个固定候选与16个明确共享seed假设均未成立；本项目数学工具不冒充游戏方法。"},
                      {"label": "状态反馈与运动校正", "target": "state-feedback-scope", "note": "4个实际对象、12337字段原位、输入缓存到声音集合连接及178×6运动配置；真实触发和战斗窗口仍缺。"},
                      {"label": "核心入口两处目标重建", "target": "core-entry-dispatch", "note": "1777导出无原位目标字节；主入口两处间接地址与上下文槽0x40取得版本固定投影，玩法方法仍缺。"},
                      {"label": "入口19项上下文传送", "target": "core-context-scope", "note": "17保存值加返回地址/种子全量定位；下一条件分支拒绝扩推，未恢复玩法方法。"},
                      {"label": "后续59步栈值与分支", "target": "stack-value-scope", "note": "6类规则、69次符号写入及28次条件证明；下一位运算规则仍待审查，不等于VM/玩法恢复。"},
                      {"label": "30步位运算与部分覆盖", "target": "logic-value-scope", "note": "64/32位分开，36次混合宽度写入和S+144→S+80来源恒等式；未知RDX低位未设为常数。"},
                      {"label": "69步状态位与条件搬移", "target": "flags-scope", "note": "X!=1值来源、WORD/SHR、16对齐情况和条件256B搬移；不默认ABI余数或玩法消费者。"},
                      {"label": "16种几何与源流实际消费者", "target": "geometry-scope", "note": "每种3步后均到源流选择；X==1/X!=1两分支与32个条件后继分别保留，不等于玩法判断。"},
                      {"label": "32情况各44步与新寄存器布局", "target": "branches-scope", "note": "只约束flags已知位；R11倒读/R8正读及各自保存/分发寄存器分别恢复，未猜玩法含义。"},
                      {"label": "新布局续流和虚拟区实际读取", "target": "layouts-scope", "note": "倒向63/正向28步各保留16几何；新RDI/R11/R9布局和正向无raw读取分别保留，不补未知值。"},
                      {"label": "条件未知值与RDI布局继续", "target": "follow-scope", "note": "RDI各97/正向各11步；U仅为正常完成时的未知快照，NOR往返和不同ZF不冒充玩法或实机数据。"},
                      {"label": "DLL入口身份与七个条件上下文", "target": "entry-role-scope", "note": "标准加载/x64 ABI条件下X=fdwReason与S余数0；原48情况冻结，7状态只准备、0后继投影，尚非玩法方法。"},
                      {"label": "七个加载条件状态的100步后继", "target": "loader-follow-scope", "note": "V−1的4B传送、NOR32通知值与新源重设；保留U/V别名和未知高位，未恢复玩法方法/窗口。"},
                      {"label": "保存区读取和状态位合成", "target": "loader-consumers-scope", "note": "七状态85步，S+88低4B零来源与两个flags快照掩码组合；不是实际游戏执行证明。"},
                      {"label": "加载状态位与WORD消费者", "target": "loader-bits-scope", "note": "七状态119步，基址往返、ADD/NAND旧flags互补合成、WORD6到反ZF选择片段；不是时间窗口或已完成源切换。"},
                      {"label": "掩码后的实际编码源与key修复", "target": "loader-masks-scope", "note": "通知掩码合并后送入RDI源重设，另有reverse WORD/SHR与S内QWORD写；人工key修复样例单独记账。"},
                      {"label": "V条件分区与新布局续流", "target": "loader-resume-scope", "note": "八活动状态405具名步，七次固定源前缀和两条沿用返回另计；V读取前别名与不同R10布局严格保留。"},
                      {"label": "再次换流与未定义死值合同", "target": "handoff-scope", "note": "八条件726具名步与六固定前缀另计；两新布局交接、classic游标push及SS读取死值区间单独审查，未提交下一RET尾或flags选源。"},
                      {"label": "原生交接目标与RSI倒向布局", "target": "exit-scope", "note": "五续流268具名步，三40指令交接边界另计；RVA0x96a854已知但无raw，完整玩法函数仍缺。"},
                      {"label": "原生交接恢复矩阵", "target": "exit-native", "note": "15GPR、旧flags及S+64目标来源分别核验，不称返回entry caller或观测成功执行。"},
                      {"label": "非零U返回与DWORD帧几何", "target": "callbacks-scope", "note": "三续流66具名步、两新callback返回及两人工4B临界几何分别计数；原caller目标和BOOL低32仍未知。"},
                      {"label": "有序换流事件与模式继承", "target": "stream-scope", "note": "自然34普通步+1换流、祖先93+2重放分别计数，五固定表项不扩为通用CPU模拟。"},
                      {"label": "跨布局事件链", "target": "stream-events", "note": "events按序引用普通steps与source_handoffs；起始/最终mode、V别名及原子提交分别核验。"},
                      {"label": "加载混合位宽与保存区写入", "target": "logic-scope", "note": "三活动状态15个自然事件；ADD64计算出的S地址被实际QWORD写消费，NAND32和ADD32保持4B结果/8Bflags。"},
                      {"label": "保存地址的实际消费者", "target": "logic-events", "note": "两条RSI条件分别保留，S+88的8B写与旧flags槽覆盖可追溯；不是外部或游戏内存写入。"},
                      {"label": "真实输入配置脚本与资源键", "target": "input-consumer-config", "note": "InputConfig→DeviceInputConfig及breakqueue/cache三PPtr与容器反向引用原位复读；运行时加载者仍缺。"},
                      {"label": "事件、Action与ID分发表缺口", "target": "input-consumer-event", "note": "event28的三条原wire→Action→4B Logic行核验；Reader元数据不等于方法体。"},
                      {"label": "三原生文件中的精确资源键", "target": "input-consumer-native", "note": "六个明确类名/资源键与两编码分别核验；字节命中或阴性均不补造消费函数。"},
                      {"label": "REA工具实际接入与能力边界", "target": "rea-tool-scope", "note": "发布版命令和固定源码组件分开；10控制检查通过，两游戏metadata拒绝，不增加已恢复游戏方法数。"},
                      {"label": "输入模块范围", "target": "input-native-scope", "note": "22 个明确文件的导入与局部指令调查。"},
                      {"label": "窗口代码缺口", "target": "combat-window-evidence-gap", "note": "攻击/闪避/振刀消费者与窗口尚未恢复。"},
                      {"label": "客户端 RPC 类型", "target": "network-rpc-types", "note": "Server 字样不代表拿到服务端源码。"}],
        "evidence": [{"path": str(report_path.relative_to(ROOT)), "sha256": digest(report_path),
                      "detail": "原始安装文件与派生 CAB 按各自已保存指纹重新校验；这是同版本性证据，不是运行正确性验证。"},
                     {"path": "artifacts/game-research/combat/inventory.json", "detail": "仅目录路径与文件大小；目录排除列表明确记录，部分排除目录另有定向 PE/metadata 检查。"},
                     {"path": "artifacts/game-research/combat/action-probe.json", "detail": "明确列出的普通文件进行了内容检查；不能将目录条目数写成内容解析完成数。"}],
        "unknowns": ["攻击、闪避、振刀的核心执行函数及其准确有效窗口尚未完整恢复。",
                     "受保护 GameAssembly/UnityPlayer 与非标准 IL2CPP metadata 尚无完整方法映射。",
                     "没有拿到运营方服务端源码；本地出现 Server/RPC/Hit 名称不能证实其部署位置、职责或最终裁决权。",
                     "没有针对真实游戏运行、网络往返、输入到屏幕延迟或性能收益的本轮动态证据。"],
        "researchNotes": ["从索引到资源、字段、引用再到消费者逐步推进；字符串命中只是入口，不能称为一击定位到完整函数。",
                         "源文件未变化只覆盖此次指纹清单，不宣称全安装目录或系统状态未变化。"],
        "sources": [{"title": "目标与进度", "url": "../research-goal.md"}]}
    (ROOT / "docs/performance/reference/entries-coverage.json").write_text(json.dumps([entry], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verified_files": len(checked), "game_files": sum(f["original_game_file"] for f in checked),
                      "decoded_bundles": len(audits), "report": str(report_path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
