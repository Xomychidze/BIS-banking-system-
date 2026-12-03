import type { paths } from './schema';
import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { map } from 'rxjs';
import type { DemoClock, FraudCase, FraudStatus } from '../../features/backoffice/fraud.model';
import type { CasinoBet, CasinoRules, CasinoSeed, CasinoVerify, ChainState, ChainVerify, TransferProof } from './extra.model';
import type { KycApplication, KycSubmitRequest, Account, AccessToken, Card, CardIssued, Deposit, DepositOpenRequest, CardIssueRequest, Money, LoginRequest, RegisterRequest, StatementPage, Transfer, TransferRequest, User } from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = '/api/v1';

  login(body: LoginRequest) {
    return this.http.post<AccessToken>(`${this.base}/auth/login`, body);
  }

  register(body: RegisterRequest) {
    return this.http.post<User>(`${this.base}/auth/register`, body);
  }

  accounts() {
    return this.http
      .get<{ items: Account[] }>(`${this.base}/accounts`)
      .pipe(map(r => r.items));
  }

  openAccount(currency: Account['currency']) {
    return this.http.post<Account>(`${this.base}/accounts`, { currency });
  }

  topup(accountId: string, amount: Money, idempotencyKey: string = crypto.randomUUID()) {
    return this.http.post<Account>(`${this.base}/accounts/${accountId}/topup`, { amount }, {
      headers: { 'Idempotency-Key': idempotencyKey },
    });
  }

  cards() {
    return this.http.get<{ items: Card[] }>(`${this.base}/cards`).pipe(map(r => r.items));
  }

  issueCard(body: CardIssueRequest) {
    return this.http.post<CardIssued>(`${this.base}/cards`, body);
  }

  cardAction(id: string, action: 'freeze' | 'unfreeze' | 'close') {
    return this.http.post<Card>(`${this.base}/cards/${id}/${action}`, {});
  }

  statement(accountId: string, limit = 3, cursor?: string | null) {
    const params: Record<string, string | number> = { limit };
    if (cursor) params['cursor'] = cursor;
    return this.http.get<StatementPage>(`${this.base}/accounts/${accountId}/statement`, { params });
  }

  deposits() {
    return this.http.get<{ items: Deposit[] }>(`${this.base}/deposits`).pipe(map(r => r.items));
  }

  openDeposit(body: DepositOpenRequest, idempotencyKey: string = crypto.randomUUID()) {
    return this.http.post<Deposit>(`${this.base}/deposits`, body, { headers: { 'Idempotency-Key': idempotencyKey } });
  }

  closeDeposit(id: string, idempotencyKey: string = crypto.randomUUID()) {
    return this.http.post<Deposit>(`${this.base}/deposits/${id}/close`, {}, { headers: { 'Idempotency-Key': idempotencyKey } });
  }

  // ---- казино (демо-деньги) ----
  casinoRules() { return this.http.get<CasinoRules>(`${this.base}/casino/rules`); }
  casinoSeed() { return this.http.get<CasinoSeed>(`${this.base}/casino/seed`); }
  casinoRotate(clientSeed?: string) {
    return this.http.post<{ active: CasinoSeed; revealed: CasinoSeed | null }>(`${this.base}/casino/seed/rotate`, clientSeed ? { client_seed: clientSeed } : {});
  }
  casinoBets() { return this.http.get<{ items: CasinoBet[] }>(`${this.base}/casino/bets`).pipe(map(r => r.items)); }
  casinoBet(body: { account_id: string; amount: Money; game: 'dice' | 'slots'; target?: number }, idempotencyKey: string = crypto.randomUUID()) {
    return this.http.post<CasinoBet>(`${this.base}/casino/bets`, body, { headers: { 'Idempotency-Key': idempotencyKey } });
  }
  casinoVerify(id: string) { return this.http.get<CasinoVerify>(`${this.base}/casino/bets/${id}/verify`); }

  // ---- цепочка блоков ----
  chain() { return this.http.get<ChainState>(`${this.base}/chain`); }
  chainVerify() { return this.http.post<ChainVerify>(`${this.base}/chain/verify`, {}); }
  transferProof(id: string) { return this.http.get<TransferProof>(`${this.base}/chain/proof/${id}`); }

  transfer(body: TransferRequest, idempotencyKey: string = crypto.randomUUID()) {
    return this.http.post<Transfer>(`${this.base}/transfers`, body, {
      headers: { 'Idempotency-Key': idempotencyKey },
    });
  }

  kycSubmit(body: KycSubmitRequest) {
    return this.http.post<KycApplication>(`${this.base}/kyc/applications`, body);
  }

  kycMine() {
    return this.http.get<{ item: KycApplication | null }>(`${this.base}/kyc/applications/mine`).pipe(map(r => r.item));
  }


  backofficeClients(q = '') {
    return this.http
      .get<{
        items: paths['/backoffice/clients']['get']['responses'][200]['content']['application/json']['items']
      }>(`${this.base}/backoffice/clients`, { params: { q } })
      .pipe(map(r => r.items));
  }


  backofficeClientAccounts(userId: string) {
    return this.http.get<{
      accounts: Account[];
      cards: Card[];
    }>(`${this.base}/backoffice/clients/${userId}/accounts`);
  }

  /** Оператор закрывает счёт клиента. Строка в БД остаётся (история, выписка), статус closed. */
  backofficeCloseAccount(accountId: string, reason = '') {
    return this.http.post<Account>(`${this.base}/backoffice/accounts/${accountId}/close`, { reason });
  }

  kycQueue(status?: KycApplication['status']) {
    return this.http
      .get<{ items: KycApplication[] }>(`${this.base}/kyc/applications`, { params: status ? { status } : {} })
      .pipe(map(r => r.items));
  }

  kycDecide(id: string, decision: 'approved' | 'rejected', reason = '') {
    return this.http.post<KycApplication>(`${this.base}/kyc/applications/${id}/decision`, { decision, reason });
  }

  fraudCases(status: FraudStatus | 'all' = 'pending') {
    return this.http
      .get<{ items: FraudCase[] }>(`${this.base}/backoffice/fraud/cases`, { params: { status } })
      .pipe(map(r => r.items));
  }

  fraudDecide(id: string, action: 'release' | 'reject', note = '') {
    return this.http.post<FraudCase>(`${this.base}/backoffice/fraud/cases/${id}/${action}`, { note });
  }

  demoClock() {
    return this.http.get<DemoClock>(`${this.base}/demo/clock`);
  }

  demoClockAdvance(days: number) {
    return this.http.post<DemoClock>(`${this.base}/demo/clock/advance`, { days });
  }

  demoClockReset() {
    return this.http.post<DemoClock>(`${this.base}/demo/clock/reset`, {});
  }

  me() {
  return this.http.get<User>(`${this.base}/auth/me`);
}

  refresh() {
    return this.http.post<AccessToken>(`${this.base}/auth/refresh`, {}, { withCredentials: true });
  }

  logout() {
    return this.http.post<void>(`${this.base}/auth/logout`, {}, { withCredentials: true });
  }
}