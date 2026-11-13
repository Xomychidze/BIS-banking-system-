import type { components } from './schema';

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