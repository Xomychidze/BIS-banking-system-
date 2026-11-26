export type FraudStatus = 'pending' | 'released' | 'rejected';

export interface FraudReason { code: string; message: string; }

/** Задержанный антифродом перевод (см. FraudCase в openapi.yaml). */
export interface FraudCase {
  id: string;
  status: FraudStatus;
  from_account_id: string;
  to_account_id: string;
  owner_id: string;
  amount: { amount_minor: number; currency: 'KZT' | 'USD' | 'EUR' };
  comment?: string;
  score: number;
  reasons: FraudReason[];
  transfer_id?: string | null;
  decided_by?: string | null;
  decision_note?: string;
  created_at: string;
  decided_at?: string | null;
}

export interface DemoClock { now: string; real_now: string; offset_days: number; offset_seconds: number; }
