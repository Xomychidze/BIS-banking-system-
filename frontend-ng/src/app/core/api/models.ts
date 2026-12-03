import type { components, paths } from './schema';

type S = components['schemas'];

export type Money = S['Money'];
export type Account = S['Account'];
export type Transfer = S['Transfer'];
export type TransferRequest = S['TransferRequest'];
export type LoginRequest = S['LoginRequest'];
export type AccessToken = S['AccessToken'];
export type User = S['User'];
export type Problem = S['Problem'];
export type StatementPage = S['StatementPage'];
export type RegisterRequest = S['RegisterRequest'];
export type StatementEntry = S['StatementEntry'];
export type Card = S['Card'];
export type CardIssued = S['CardIssued'];
export type CardIssueRequest = S['CardIssueRequest'];
export type KycApplication = S['KycApplication'];
export type KycSubmitRequest = S['KycSubmitRequest'];
export type Deposit = S['Deposit'];
export type DepositOpenRequest = paths['/deposits']['post']['requestBody']['content']['application/json'];
