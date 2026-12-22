import { environment } from '../../environments/environment';

export function resolveDataPath(relativePath: string): string {
  return `${environment.dataBaseUrl}/${relativePath}`;
}

export function resolveImagePath(imageUrl: string): string {
  return imageUrl.startsWith('/') ? imageUrl : resolveDataPath(imageUrl);
}
