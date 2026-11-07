export type KycStatus = 'pending' | 'approved' | 'rejected';

export interface KycApplication {
  id: string;
  name: string;
  email: string;
  submittedAt: string;
  status: KycStatus;
}
