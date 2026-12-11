export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const body = await response.json();
  if (!response.ok) {
    const message = body.error ?? body.detail ?? "Request failed";
    throw new Error(
      typeof message === "string" ? message : JSON.stringify(message),
    );
  }
  return body as T;
}
export const query = (team: string, date: string) =>
  `?team_id=${encodeURIComponent(team)}&as_of=${encodeURIComponent(date)}`;
