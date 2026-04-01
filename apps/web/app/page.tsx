
async function getHealth() {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8100";
  try {
    const res = await fetch(`${base}/health`, { cache: "no-store" });
    if (!res.ok) return { ok: false };
    return res.json();
  } catch {
    return { ok: false };
  }
}

export default async function HomePage() {
  const health = await getHealth();

  return (
    <main style={{ minHeight: "100vh", padding: 32, fontFamily: "Arial, sans-serif" }}>
      <h1>DinkZone</h1>
      <p>Private internal testing environment</p>

      <section style={{ marginTop: 24, padding: 16, border: "1px solid #ddd", borderRadius: 12 }}>
        <h2>System Status</h2>
        <pre>{JSON.stringify(health, null, 2)}</pre>
      </section>

      <section style={{ marginTop: 24 }}>
        <h2>Core Model</h2>
        <ul>
          <li>Players pay court owners directly</li>
          <li>Court owners preload DZ Credits</li>
          <li>Each confirmed booking burns owner DZ Credits</li>
          <li>Ledger-based credit tracking from day one</li>
        </ul>
      </section>
    </main>
  );
}

