export type DataErrorKind = 'http' | 'not-found' | 'malformed';

export interface DataError {
  readonly kind: DataErrorKind;
  readonly message: string;
  readonly status?: number;
}

export type DataResult<T> =
  | { readonly ok: true; readonly data: T }
  | { readonly ok: false; readonly error: DataError };
