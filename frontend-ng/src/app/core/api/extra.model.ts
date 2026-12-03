import type { Money } from './models';

/** Модели казино и цепочки блоков (контракт: services/bank/openapi.yaml). */
export interface CasinoRules {
  game: string; currency: 'KZT'; rtp_percent: number; house_edge_percent: number;
  min_bet: Money; max_bet: Money; max_payout: Money; daily_loss_limit: Money; lost_last_24h: Money;
  how_it_works: string; demo: string;
  games: string[];
  slots: { rtp_percent: number; symbols: string[]; paytable: { combo: string; multiplier: number; chance_percent: number }[]; max_bet: Money };
}
export interface CasinoSeed {
  id: string; server_seed_hash: string; client_seed: string; nonce: number; active: boolean;
  server_seed: string | null; revealed_at: string | null;
}
export interface CasinoBet {
  id: string; game: 'dice' | 'slots'; reels?: string[]; multiplier?: number; amount: Money; target: number; roll: number; roll_hundredths: number;
  win: boolean; payout: Money; net: Money; nonce: number; seed_hash: string; client_seed: string;
  server_seed: string | null; created_at: string;
}
export type CasinoVerify =
  | { verifiable: false; reason: string }
  | { verifiable: true; hash_matches: boolean; recomputed_roll: number; roll: number; roll_matches: boolean; win_matches: boolean };

export interface ChainBlock {
  height: number; block_hash: string; prev_hash: string; merkle_root: string;
  first_posting_id: number; last_posting_id: number; postings_count: number; sealed_at: string;
}
export interface ChainState { height: number; head_hash: string; pending_postings: number; blocks: ChainBlock[]; anchor_hint: string; }
export interface ChainVerify {
  ok: boolean; blocks_checked: number; first_bad_height: number | null;
  problems: { height: number; problems: string[] }[]; head_hash: string; head_height: number;
}
export interface TransferProof {
  entry_id: string; verified: boolean;
  block: Omit<ChainBlock, 'first_posting_id' | 'last_posting_id'>;
  postings: { posting_id: number; leaf_hash: string; merkle_path: unknown[]; verified: boolean }[];
}
