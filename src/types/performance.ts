export type SessionPreset = 'baseline' | 'priority_above_normal' | 'physical_cores';
export type GameProfilePreset = 'latency' | 'competitive';
export type CaptureCollectionMode = 'full' | 'application';

export interface GameInstall {
    root: string;
    exe: string;
    quality_path: string | null;
    boot_path: string | null;
}

export interface GameProcess {
    pid: number;
    name: string;
    path: string;
    started_at: number;
}

export interface SessionStatus {
    state: 'idle' | 'active' | 'recovery_required' | 'restore_failed';
    id: string | null;
    pid: number | null;
    preset: SessionPreset | null;
    started_at: number | null;
    changes: string[];
    errors: string[];
}

export interface PerformanceStatus {
    cpu_model: string;
    gpu_name: string;
    logical_cores: number;
    physical_cores: number;
    memory_total_mb: number;
    memory_available_mb: number;
    game_install: GameInstall | null;
    games: GameProcess[];
    session: SessionStatus;
    warnings: string[];
}

export interface GameProfileRequest {
    path: string;
    preset: GameProfilePreset;
    fps_cap: number | null;
}

export interface GameProfileChange {
    field: string;
    before: unknown;
    after: unknown;
}

export interface GameProfilePreview {
    path: string;
    preset: GameProfilePreset;
    original_hash: string;
    changes: GameProfileChange[];
    warnings: string[];
}

export interface GameProfileReceipt {
    backup_id: string;
    path: string;
    changes: GameProfileChange[];
    applied_hash: string;
    restored: boolean;
    created_at: number;
    original_hash: string;
    state: string;
}

export type CaptureState = 'idle' | 'preparing' | 'warming_up' | 'capturing' | 'analyzing' | 'cancelling' | 'cancelled' | 'completed' | 'failed';
export interface CaptureStatus {
    state: CaptureState;
    capture_id: string | null;
    started_at: string | null;
    elapsed_seconds: number;
    remaining_seconds: number;
    benchmark_id: string | null;
    error: string | null;
}

export interface CaptureContext {
    collection_mode?: CaptureCollectionMode | null;
    session_snapshot?: unknown;
    process_path?: string | null;
    pid?: number | null;
    process_start_time?: number | null;
    game_exe_sha256?: string | null;
    resolution?: [number, number] | null;
    quality_config_sha256?: string | null;
    [key: string]: unknown;
}

export interface CaptureAnalysis {
    schema: string;
    metric_column: string;
    metric_definition: string;
    application: string | null;
    pid: number | null;
    swap_chain: string | null;
    total_rows: number;
    selected_rows: number;
    valid_frames: number;
    invalid_frames: number;
    dropped_frames: number;
    generated_frames: number;
    unknown_frame_type_frames: number;
    other_swap_chain_rows: number;
    observed_seconds: number | null;
    frame_type_coverage: string;
    stats: {
        mean_frame_time_ms: number | null;
        p50_ms: number | null;
        p95_ms: number | null;
        p99_ms: number | null;
        average_fps: number | null;
        one_percent_low_fps: number | null;
        stutter_over_33_3_percent: number | null;
        stutter_over_50_percent: number | null;
    };
    warnings: string[];
}

export interface BenchmarkRecord {
    id: string;
    created_at: string;
    label: string;
    scenario: string;
    source: 'presentmon_capture' | 'import';
    status: 'completed' | 'failed' | 'cancelled';
    error: string | null;
    raw_csv_path: string;
    metadata_path: string;
    csv_sha256: string | null;
    context: CaptureContext;
    analysis: CaptureAnalysis | null;
    warnings: string[];
}

export interface ComparisonMetrics {
    average_fps_change_percent: number | null;
    p99_change_percent: number | null;
    one_percent_low_change_percent: number | null;
}

export interface ComparisonReport {
    strictly_comparable: boolean;
    matched_recorded_context: boolean;
    pair_count: number;
    minimum_pairs: number;
    conclusion_allowed: boolean;
    conclusion: string;
    reasons: string[];
    pairs: (ComparisonMetrics & { baseline_id: string; candidate_id: string })[];
    summary: ComparisonMetrics | null;
}
