"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8100";
const PAGE_SIZE = 8;

type Health = {
  status: string;
  app: string;
  env: string;
};

type DashboardCounts = {
  owner_count: number;
  pending_owner_count: number;
  court_count: number;
  booking_count: number;
  pending_booking_count: number;
  confirmed_booking_count: number;
  completed_booking_count: number;
  total_operating_credits: number;
  total_promo_credits: number;
};

type PublicCourt = {
  id: string;
  owner_id: string;
  name: string;
  location: string;
  hourly_rate: number;
  dz_credit_burn_per_booking: number;
  owner_business_name: string;
};

type AdminOwner = {
  id: string;
  business_name: string;
  contact_name: string | null;
  email: string;
  phone: string | null;
  city: string | null;
  signup_status: string;
  operating_credit_balance: number;
  promo_credit_balance: number;
  active_credit_balance: number;
  court_count: number;
  booking_count: number;
  created_at: string;
};

type AdminBooking = {
  id: string;
  status: string;
  player_name: string | null;
  player_email: string | null;
  player_phone: string | null;
  court_id: string;
  court_name: string;
  owner_id: string;
  owner_business_name: string;
  requested_date: string | null;
  requested_time: string | null;
  party_size: number;
  open_play: boolean;
  payment_reference: string | null;
  notes: string | null;
  admin_notes: string | null;
  credit_charged_at: string | null;
  created_at: string;
};

type ActivityLog = {
  id: string;
  actor_label: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  message: string;
  created_at: string;
};

type PageResult<T> = {
  items: T[];
  total_count: number;
};

type OwnerForm = {
  business_name: string;
  contact_name: string;
  email: string;
  phone: string;
  city: string;
  facility_address: string;
  facility_notes: string;
};

type BookingForm = {
  player_name: string;
  player_email: string;
  player_phone: string;
  court_id: string;
  requested_date: string;
  requested_time: string;
  party_size: string;
  open_play: boolean;
  notes: string;
};

const emptyDashboard: DashboardCounts = {
  owner_count: 0,
  pending_owner_count: 0,
  court_count: 0,
  booking_count: 0,
  pending_booking_count: 0,
  confirmed_booking_count: 0,
  completed_booking_count: 0,
  total_operating_credits: 0,
  total_promo_credits: 0,
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const text = await res.text();
  if (!res.ok) {
    let detail = text;
    try {
      detail = JSON.parse(text).detail ?? text;
    } catch {
      detail = text;
    }
    throw new Error(detail || `Request failed with status ${res.status}`);
  }
  return (text ? JSON.parse(text) : undefined) as T;
}

function buildQuery(params: Record<string, string | number | null | undefined>) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== "") {
      query.set(key, String(value));
    }
  });
  return query.toString();
}

function shortId(id: string) {
  return id.slice(0, 8);
}

function dateLabel(value: string | null) {
  if (!value) return "Not set";
  return new Date(value).toLocaleString();
}

export default function HomePage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [dashboard, setDashboard] = useState<DashboardCounts>(emptyDashboard);
  const [courts, setCourts] = useState<PublicCourt[]>([]);
  const [owners, setOwners] = useState<PageResult<AdminOwner>>({ items: [], total_count: 0 });
  const [bookings, setBookings] = useState<PageResult<AdminBooking>>({ items: [], total_count: 0 });
  const [activity, setActivity] = useState<PageResult<ActivityLog>>({ items: [], total_count: 0 });
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [ownerSearch, setOwnerSearch] = useState("");
  const [ownerSort, setOwnerSort] = useState("created_at");
  const [ownerOffset, setOwnerOffset] = useState(0);
  const [bookingSearch, setBookingSearch] = useState("");
  const [bookingStatus, setBookingStatus] = useState("");
  const [bookingSort, setBookingSort] = useState("created_at");
  const [bookingOffset, setBookingOffset] = useState(0);
  const [activitySearch, setActivitySearch] = useState("");
  const [topupOwnerId, setTopupOwnerId] = useState("");
  const [topupAmount, setTopupAmount] = useState("15");
  const [topupBucket, setTopupBucket] = useState<"operating" | "promo">("operating");
  const [topupMemo, setTopupMemo] = useState("Admin-approved launch top-up");
  const [adminNote, setAdminNote] = useState("Manual operator update");
  const [ownerForm, setOwnerForm] = useState<OwnerForm>({
    business_name: "",
    contact_name: "",
    email: "",
    phone: "",
    city: "",
    facility_address: "",
    facility_notes: "",
  });
  const [bookingForm, setBookingForm] = useState<BookingForm>({
    player_name: "",
    player_email: "",
    player_phone: "",
    court_id: "",
    requested_date: "",
    requested_time: "",
    party_size: "1",
    open_play: false,
    notes: "",
  });

  const ownerPageLabel = useMemo(() => {
    const start = owners.total_count === 0 ? 0 : ownerOffset + 1;
    const end = Math.min(ownerOffset + PAGE_SIZE, owners.total_count);
    return `${start}-${end} of ${owners.total_count}`;
  }, [ownerOffset, owners.total_count]);

  const bookingPageLabel = useMemo(() => {
    const start = bookings.total_count === 0 ? 0 : bookingOffset + 1;
    const end = Math.min(bookingOffset + PAGE_SIZE, bookings.total_count);
    return `${start}-${end} of ${bookings.total_count}`;
  }, [bookingOffset, bookings.total_count]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setMessage("");
    try {
      const ownerQuery = buildQuery({
        offset: ownerOffset,
        limit: PAGE_SIZE,
        search: ownerSearch,
        sort_by: ownerSort,
        sort_dir: "desc",
      });
      const bookingQuery = buildQuery({
        offset: bookingOffset,
        limit: PAGE_SIZE,
        search: bookingSearch,
        status: bookingStatus,
        sort_by: bookingSort,
        sort_dir: "desc",
      });
      const activityQuery = buildQuery({
        offset: 0,
        limit: 20,
        search: activitySearch,
        sort_dir: "desc",
      });
      const [healthData, courtData, dashboardData, ownerData, bookingData, activityData] = await Promise.all([
        api<Health>("/health"),
        api<PublicCourt[]>("/courts/public"),
        api<DashboardCounts>("/admin/dashboard"),
        api<PageResult<AdminOwner>>(`/admin/owners?${ownerQuery}`),
        api<PageResult<AdminBooking>>(`/admin/bookings?${bookingQuery}`),
        api<PageResult<ActivityLog>>(`/admin/activity?${activityQuery}`),
      ]);
      setHealth(healthData);
      setCourts(courtData);
      setDashboard(dashboardData);
      setOwners(ownerData);
      setBookings(bookingData);
      setActivity(activityData);
      const visibleOwnerIds = new Set(ownerData.items.map((owner) => owner.id));
      setTopupOwnerId((current) => {
        if (current && visibleOwnerIds.has(current)) return current;
        return ownerData.items[0]?.id ?? "";
      });
      if (!bookingForm.court_id && courtData[0]) {
        setBookingForm((current) => ({ ...current, court_id: courtData[0].id }));
      }
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Unable to load DinkZone data");
    } finally {
      setLoading(false);
    }
  }, [
    activitySearch,
    bookingForm.court_id,
    bookingOffset,
    bookingSearch,
    bookingSort,
    bookingStatus,
    ownerOffset,
    ownerSearch,
    ownerSort,
    topupOwnerId,
  ]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function submitOwnerSignup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("");
    try {
      const created = await api<{ id: string; business_name: string }>("/owner-signups", {
        method: "POST",
        body: JSON.stringify(ownerForm),
      });
      setMessage(`Owner signup stored: ${created.business_name}`);
      setOwnerForm({
        business_name: "",
        contact_name: "",
        email: "",
        phone: "",
        city: "",
        facility_address: "",
        facility_notes: "",
      });
      await loadData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Owner signup failed");
    }
  }

  async function submitBookingRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("");
    try {
      const created = await api<{ id: string; status: string }>("/booking-requests", {
        method: "POST",
        body: JSON.stringify({
          ...bookingForm,
          player_email: bookingForm.player_email.trim() || null,
          player_phone: bookingForm.player_phone.trim() || null,
          court_id: bookingForm.court_id || null,
          party_size: Number(bookingForm.party_size || 1),
          requested_date: bookingForm.requested_date.trim() || null,
          requested_time: bookingForm.requested_time.trim() || null,
          notes: bookingForm.notes.trim() || null,
        }),
      });
      setMessage(`Booking request ${shortId(created.id)} stored as ${created.status}`);
      setBookingForm({
        player_name: "",
        player_email: "",
        player_phone: "",
        court_id: courts[0]?.id ?? "",
        requested_date: "",
        requested_time: "",
        party_size: "1",
        open_play: false,
        notes: "",
      });
      await loadData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Booking request failed");
    }
  }

  async function topupOwner(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!topupOwnerId) {
      setMessage("Choose an owner before approving a top-up");
      return;
    }
    try {
      await api(`/admin/owners/${topupOwnerId}/credits/topup`, {
        method: "POST",
        body: JSON.stringify({
          amount: Number(topupAmount),
          bucket: topupBucket,
          memo: topupMemo,
          actor_label: "admin-console",
        }),
      });
      setMessage(`${topupAmount} ${topupBucket} credits approved`);
      await loadData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Top-up failed");
    }
  }

  async function updateBookingStatus(bookingId: string, status: string) {
    try {
      await api(`/admin/bookings/${bookingId}/status`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          admin_notes: adminNote,
          actor_label: "admin-console",
        }),
      });
      setMessage(`Booking ${shortId(bookingId)} moved to ${status}`);
      await loadData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Status update failed");
    }
  }

  async function updateOwnerStatus(ownerId: string, status: string) {
    try {
      await api(`/admin/owners/${ownerId}/status`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          actor_label: "admin-console",
        }),
      });
      setMessage(`Owner ${shortId(ownerId)} moved to ${status}`);
      await loadData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Owner status update failed");
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">AIFI TECH operations</p>
          <h1>DinkZone launch console</h1>
          <p className="lede">
            GameChanger Sports Facility leads launch intake for owner onboarding, player booking requests,
            open play demand, and manual operator confirmation.
          </p>
        </div>
        <div className="status-card">
          <span className={health?.status === "ok" ? "status-dot ok" : "status-dot"} />
          <div>
            <strong>{health?.app ?? "DinkZone"}</strong>
            <span>{health?.env ?? "offline"}</span>
          </div>
        </div>
      </header>

      {message ? <div className="notice">{message}</div> : null}
      {loading ? <div className="notice muted">Loading live DinkZone records...</div> : null}

      <section className="dashboard-grid" aria-label="Launch counts">
        <Metric label="Owners" value={dashboard.owner_count} />
        <Metric label="Pending owners" value={dashboard.pending_owner_count} />
        <Metric label="Bookings" value={dashboard.booking_count} />
        <Metric label="Pending bookings" value={dashboard.pending_booking_count} />
        <Metric label="Confirmed" value={dashboard.confirmed_booking_count} />
        <Metric label="Completed" value={dashboard.completed_booking_count} />
        <Metric label="Operating credits" value={dashboard.total_operating_credits} />
        <Metric label="Promo credits" value={dashboard.total_promo_credits} />
      </section>

      <section className="split">
        <form className="panel" onSubmit={submitOwnerSignup}>
          <div className="panel-head">
            <p className="eyebrow">Court owners</p>
            <h2>Owner signup</h2>
          </div>
          <label>
            Business name
            <input
              required
              value={ownerForm.business_name}
              onChange={(event) => setOwnerForm({ ...ownerForm, business_name: event.target.value })}
            />
          </label>
          <label>
            Contact name
            <input
              required
              value={ownerForm.contact_name}
              onChange={(event) => setOwnerForm({ ...ownerForm, contact_name: event.target.value })}
            />
          </label>
          <div className="field-row">
            <label>
              Email
              <input
                required
                type="email"
                value={ownerForm.email}
                onChange={(event) => setOwnerForm({ ...ownerForm, email: event.target.value })}
              />
            </label>
            <label>
              Phone
              <input value={ownerForm.phone} onChange={(event) => setOwnerForm({ ...ownerForm, phone: event.target.value })} />
            </label>
          </div>
          <div className="field-row">
            <label>
              City
              <input value={ownerForm.city} onChange={(event) => setOwnerForm({ ...ownerForm, city: event.target.value })} />
            </label>
            <label>
              Facility address
              <input
                value={ownerForm.facility_address}
                onChange={(event) => setOwnerForm({ ...ownerForm, facility_address: event.target.value })}
              />
            </label>
          </div>
          <label>
            Launch notes
            <textarea
              value={ownerForm.facility_notes}
              onChange={(event) => setOwnerForm({ ...ownerForm, facility_notes: event.target.value })}
            />
          </label>
          <button type="submit">Store owner signup</button>
        </form>

        <form className="panel" onSubmit={submitBookingRequest}>
          <div className="panel-head">
            <p className="eyebrow">Players</p>
            <h2>Booking request</h2>
          </div>
          <label>
            Player name
            <input
              required
              value={bookingForm.player_name}
              onChange={(event) => setBookingForm({ ...bookingForm, player_name: event.target.value })}
            />
          </label>
          <div className="field-row">
            <label>
              Email
              <input
                type="email"
                value={bookingForm.player_email}
                onChange={(event) => setBookingForm({ ...bookingForm, player_email: event.target.value })}
              />
            </label>
            <label>
              Phone
              <input
                value={bookingForm.player_phone}
                onChange={(event) => setBookingForm({ ...bookingForm, player_phone: event.target.value })}
              />
            </label>
          </div>
          <label>
            Court
            <select value={bookingForm.court_id} onChange={(event) => setBookingForm({ ...bookingForm, court_id: event.target.value })}>
              {courts.map((court) => (
                <option value={court.id} key={court.id}>
                  {court.owner_business_name} - {court.name}
                </option>
              ))}
            </select>
          </label>
          <div className="field-row">
            <label>
              Date
              <input
                value={bookingForm.requested_date}
                onChange={(event) => setBookingForm({ ...bookingForm, requested_date: event.target.value })}
                placeholder="April 18"
              />
            </label>
            <label>
              Time
              <input
                value={bookingForm.requested_time}
                onChange={(event) => setBookingForm({ ...bookingForm, requested_time: event.target.value })}
                placeholder="6:00 PM"
              />
            </label>
          </div>
          <div className="field-row">
            <label>
              Party size
              <input
                min="1"
                type="number"
                value={bookingForm.party_size}
                onChange={(event) => setBookingForm({ ...bookingForm, party_size: event.target.value })}
              />
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={bookingForm.open_play}
                onChange={(event) => setBookingForm({ ...bookingForm, open_play: event.target.checked })}
              />
              Open play request
            </label>
          </div>
          <label>
            Request notes
            <textarea value={bookingForm.notes} onChange={(event) => setBookingForm({ ...bookingForm, notes: event.target.value })} />
          </label>
          <button type="submit">Store booking request</button>
        </form>
      </section>

      <section className="panel">
        <div className="panel-head row-head">
          <div>
            <p className="eyebrow">Admin</p>
            <h2>Operator actions</h2>
          </div>
        </div>
        <div className="action-grid">
          <form onSubmit={topupOwner} className="action-card">
            <h3>Approve credits</h3>
            <label>
              Owner
              <select value={topupOwnerId} onChange={(event) => setTopupOwnerId(event.target.value)}>
                {owners.items.map((owner) => (
                  <option key={owner.id} value={owner.id}>
                    {owner.business_name}
                  </option>
                ))}
              </select>
            </label>
            <div className="field-row">
              <label>
                Amount
                <input min="1" type="number" value={topupAmount} onChange={(event) => setTopupAmount(event.target.value)} />
              </label>
              <label>
                Bucket
                <select value={topupBucket} onChange={(event) => setTopupBucket(event.target.value as "operating" | "promo")}>
                  <option value="operating">Operating</option>
                  <option value="promo">Promo</option>
                </select>
              </label>
            </div>
            <label>
              Memo
              <input value={topupMemo} onChange={(event) => setTopupMemo(event.target.value)} />
            </label>
            <button type="submit">Approve top-up</button>
          </form>
          <div className="action-card">
            <h3>Status note</h3>
            <label>
              Operator note
              <textarea value={adminNote} onChange={(event) => setAdminNote(event.target.value)} />
            </label>
            <p>
              Confirming a booking charges 15 credits from promo first, then operating credits. Re-confirming a charged booking does not
              double-charge.
            </p>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head row-head">
          <div>
            <p className="eyebrow">Admin table</p>
            <h2>Booking queue</h2>
          </div>
          <span className="page-label">{bookingPageLabel}</span>
        </div>
        <div className="table-controls">
          <input
            placeholder="Search bookings"
            value={bookingSearch}
            onChange={(event) => {
              setBookingOffset(0);
              setBookingSearch(event.target.value);
            }}
          />
          <select
            value={bookingStatus}
            onChange={(event) => {
              setBookingOffset(0);
              setBookingStatus(event.target.value);
            }}
          >
            <option value="">All statuses</option>
            <option value="pending">Pending</option>
            <option value="confirmed">Confirmed</option>
            <option value="cancelled">Cancelled</option>
            <option value="completed">Completed</option>
          </select>
          <select value={bookingSort} onChange={(event) => setBookingSort(event.target.value)}>
            <option value="created_at">Newest</option>
            <option value="requested_date">Requested date</option>
            <option value="player_name">Player</option>
            <option value="court_name">Court</option>
            <option value="owner_business_name">Owner</option>
            <option value="status">Status</option>
          </select>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Request</th>
                <th>Court</th>
                <th>Status</th>
                <th>Credits</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {bookings.items.map((booking) => (
                <tr key={booking.id}>
                  <td>
                    <strong>{booking.player_name ?? "Unknown player"}</strong>
                    <span>{booking.player_email ?? booking.player_phone ?? "No contact stored"}</span>
                    <small>
                      {booking.requested_date ?? "Date open"} {booking.requested_time ?? ""}
                      {booking.open_play ? " - open play" : ""}
                    </small>
                    <details>
                      <summary>Notes</summary>
                      <p>{booking.notes || "No player notes"}</p>
                      <p>{booking.admin_notes || "No operator notes"}</p>
                    </details>
                  </td>
                  <td>
                    <strong>{booking.court_name}</strong>
                    <span>{booking.owner_business_name}</span>
                  </td>
                  <td>
                    <span className={`pill ${booking.status}`}>{booking.status}</span>
                  </td>
                  <td>{booking.credit_charged_at ? `Charged ${dateLabel(booking.credit_charged_at)}` : "Not charged"}</td>
                  <td>
                    <div className="button-row">
                      <button type="button" onClick={() => updateBookingStatus(booking.id, "confirmed")}>
                        Confirm
                      </button>
                      <button type="button" onClick={() => updateBookingStatus(booking.id, "completed")}>
                        Complete
                      </button>
                      <button type="button" className="secondary" onClick={() => updateBookingStatus(booking.id, "cancelled")}>
                        Cancel
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {bookings.items.length === 0 ? (
                <tr>
                  <td colSpan={5}>No booking records found.</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <Pager
          offset={bookingOffset}
          total={bookings.total_count}
          onPrevious={() => setBookingOffset(Math.max(0, bookingOffset - PAGE_SIZE))}
          onNext={() => setBookingOffset(bookingOffset + PAGE_SIZE)}
        />
      </section>

      <section className="panel">
        <div className="panel-head row-head">
          <div>
            <p className="eyebrow">Admin table</p>
            <h2>Owner pipeline</h2>
          </div>
          <span className="page-label">{ownerPageLabel}</span>
        </div>
        <div className="table-controls">
          <input
            placeholder="Search owners"
            value={ownerSearch}
            onChange={(event) => {
              setOwnerOffset(0);
              setOwnerSearch(event.target.value);
            }}
          />
          <select value={ownerSort} onChange={(event) => setOwnerSort(event.target.value)}>
            <option value="created_at">Newest</option>
            <option value="business_name">Business</option>
            <option value="email">Email</option>
            <option value="city">City</option>
            <option value="signup_status">Status</option>
            <option value="operating_credit_balance">Operating credits</option>
            <option value="promo_credit_balance">Promo credits</option>
          </select>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Owner</th>
                <th>Status</th>
                <th>Credits</th>
                <th>Activity</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {owners.items.map((owner) => (
                <tr key={owner.id}>
                  <td>
                    <strong>{owner.business_name}</strong>
                    <span>{owner.contact_name ?? "No contact"} - {owner.email}</span>
                    <small>{owner.city ?? "City not set"}</small>
                  </td>
                  <td>
                    <span className={`pill ${owner.signup_status}`}>{owner.signup_status}</span>
                  </td>
                  <td>
                    <strong>{owner.active_credit_balance} total</strong>
                    <span>{owner.promo_credit_balance} promo / {owner.operating_credit_balance} operating</span>
                  </td>
                  <td>
                    <span>{owner.court_count} courts</span>
                    <span>{owner.booking_count} bookings</span>
                  </td>
                  <td>
                    <select value={owner.signup_status} onChange={(event) => updateOwnerStatus(owner.id, event.target.value)}>
                      <option value="pending">Pending</option>
                      <option value="contacted">Contacted</option>
                      <option value="approved">Approved</option>
                      <option value="active">Active</option>
                      <option value="rejected">Rejected</option>
                    </select>
                  </td>
                </tr>
              ))}
              {owners.items.length === 0 ? (
                <tr>
                  <td colSpan={5}>No owner records found.</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <Pager
          offset={ownerOffset}
          total={owners.total_count}
          onPrevious={() => setOwnerOffset(Math.max(0, ownerOffset - PAGE_SIZE))}
          onNext={() => setOwnerOffset(ownerOffset + PAGE_SIZE)}
        />
      </section>

      <section className="panel">
        <div className="panel-head row-head">
          <div>
            <p className="eyebrow">Audit</p>
            <h2>Action log</h2>
          </div>
          <span className="page-label">{activity.total_count} total</span>
        </div>
        <div className="table-controls">
          <input placeholder="Search actions" value={activitySearch} onChange={(event) => setActivitySearch(event.target.value)} />
        </div>
        <div className="activity-list">
          {activity.items.map((item) => (
            <article key={item.id}>
              <strong>{item.message}</strong>
              <span>
                {item.action} - {item.actor_label} - {dateLabel(item.created_at)}
              </span>
            </article>
          ))}
          {activity.items.length === 0 ? <p>No action records found.</p> : null}
        </div>
      </section>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <article className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </article>
  );
}

function Pager({
  offset,
  total,
  onPrevious,
  onNext,
}: {
  offset: number;
  total: number;
  onPrevious: () => void;
  onNext: () => void;
}) {
  return (
    <div className="pager">
      <button type="button" className="secondary" disabled={offset === 0} onClick={onPrevious}>
        Previous
      </button>
      <button type="button" className="secondary" disabled={offset + PAGE_SIZE >= total} onClick={onNext}>
        Next
      </button>
    </div>
  );
}
