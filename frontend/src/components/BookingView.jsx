import { useCallback, useEffect, useId, useRef, useState } from 'react';
import {
  confirmBooking,
  fetchShowSeats,
  fetchTheatreShows,
  holdSeats,
  releaseBooking,
} from '../api';
import SeatMap from './SeatMap';

function formatTime(timeStr) {
  if (!timeStr) return '';
  const [hoursStr, minutesStr] = timeStr.split(':');
  const hours = Number(hoursStr);
  const period = hours >= 12 ? 'PM' : 'AM';
  const displayHours = hours % 12 || 12;
  return `${displayHours}:${minutesStr} ${period}`;
}

function formatCountdown(totalSeconds) {
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export default function BookingView({
  theatres,
  theatresLoading,
  showRefreshKey,
  seatRefreshKey,
}) {
  const [selectedTheatreId, setSelectedTheatreId] = useState('');
  const [shows, setShows] = useState([]);
  const [showsLoading, setShowsLoading] = useState(false);
  const [selectedShowId, setSelectedShowId] = useState('');

  const [seatData, setSeatData] = useState(null);
  const [seatsLoading, setSeatsLoading] = useState(false);
  const [selectedSeats, setSelectedSeats] = useState([]);

  // activeHold = { bookingId, seats, expiresAt } when the user is in the 5-min checkout step
  const [activeHold, setActiveHold] = useState(null);
  const [remainingSeconds, setRemainingSeconds] = useState(0);

  const [customerName, setCustomerName] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const nameInputRef = useRef(null);
  const phoneInputRef = useRef(null);
  const nameId = useId();
  const phoneId = useId();

  useEffect(() => {
    if (theatres.length > 0 && !selectedTheatreId) {
      setSelectedTheatreId(String(theatres[0].id));
    }
  }, [theatres, selectedTheatreId]);

  useEffect(() => {
    if (!selectedTheatreId) {
      setShows([]);
      setSelectedShowId('');
      return;
    }

    let cancelled = false;
    setShowsLoading(true);
    setErrorMsg('');

    fetchTheatreShows(selectedTheatreId)
      .then((data) => {
        if (cancelled) return;
        setShows(data);
        // keep current show selected if it's still there, otherwise pick the first one
        setSelectedShowId((prev) => {
          if (prev && data.some((s) => String(s.id) === prev)) {
            return prev;
          }
          return data.length > 0 ? String(data[0].id) : '';
        });
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMsg(err.message || 'Failed to load shows.');
        }
      })
      .finally(() => {
        if (!cancelled) setShowsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedTheatreId, showRefreshKey]);

  const loadSeats = useCallback(async (showId) => {
    if (!showId) {
      setSeatData(null);
      return;
    }
    setSeatsLoading(true);
    try {
      const data = await fetchShowSeats(showId);
      setSeatData(data);
      const unavailableSet = new Set([
        ...(data.booked_seats || []),
        ...(data.held_seats || []),
      ]);
      // drop any seats we had selected if someone else just booked or held them
      setSelectedSeats((prev) => prev.filter((seat) => !unavailableSet.has(seat)));
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load seat map.');
    } finally {
      setSeatsLoading(false);
    }
  }, []);

  useEffect(() => {
    setSelectedSeats([]);
    setSuccessMsg('');
    loadSeats(selectedShowId);
  }, [selectedShowId, seatRefreshKey, loadSeats]);

  // compute remaining time from server expiresAt so tab throttling can't drift the timer
  useEffect(() => {
    if (!activeHold) {
      setRemainingSeconds(0);
      return;
    }

    const updateTimer = () => {
      const diffMs = new Date(activeHold.expiresAt).getTime() - Date.now();
      const secs = Math.max(0, Math.ceil(diffMs / 1000));
      setRemainingSeconds(secs);

      if (secs <= 0) {
        setActiveHold(null);
        setSelectedSeats([]);
        setErrorMsg('Hold expired — seats have been released.');
        loadSeats(selectedShowId);
      }
    };

    updateTimer();
    const timerId = setInterval(updateTimer, 500);
    return () => clearInterval(timerId);
  }, [activeHold, selectedShowId, loadSeats]);

  function releaseCurrentHoldSilently() {
    if (activeHold) {
      const id = activeHold.bookingId;
      setActiveHold(null);
      releaseBooking(id).catch(() => {});
    }
  }

  function handleTheatreChange(theatreId) {
    releaseCurrentHoldSilently();
    setSelectedTheatreId(theatreId);
    setSelectedShowId('');
    setSelectedSeats([]);
    setSeatData(null);
    setErrorMsg('');
    setSuccessMsg('');
  }

  function handleShowChange(showId) {
    releaseCurrentHoldSilently();
    setSelectedShowId(showId);
    setErrorMsg('');
  }

  function handleToggleSeat(seatCode) {
    if (activeHold) return;
    setErrorMsg('');
    setSuccessMsg('');
    setSelectedSeats((prev) =>
      prev.includes(seatCode)
        ? prev.filter((s) => s !== seatCode)
        : [...prev, seatCode].sort()
    );
  }

  async function handleProceedToCheckout() {
    setErrorMsg('');
    setSuccessMsg('');

    if (!selectedShowId) {
      setErrorMsg('Please select a show first.');
      return;
    }
    if (selectedSeats.length === 0) {
      setErrorMsg('Please select at least one available seat from the map.');
      return;
    }

    setSubmitting(true);
    try {
      const hold = await holdSeats(selectedShowId, selectedSeats);
      setActiveHold({
        bookingId: hold.booking_id,
        seats: hold.seats,
        expiresAt: hold.expires_at,
      });
      await loadSeats(selectedShowId);
    } catch (err) {
      setErrorMsg(err.message || 'Could not hold selected seats.');
      // need to reload seats here in case someone else grabbed them right before us
      await loadSeats(selectedShowId);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReleaseHold() {
    if (!activeHold) return;
    setSubmitting(true);
    setErrorMsg('');
    try {
      await releaseBooking(activeHold.bookingId);
      setActiveHold(null);
      setSelectedSeats([]);
      await loadSeats(selectedShowId);
    } catch (err) {
      setActiveHold(null);
      setErrorMsg(err.message || 'Could not release hold.');
      await loadSeats(selectedShowId);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmSubmit(e) {
    e.preventDefault();
    if (!activeHold) return;
    setErrorMsg('');
    setSuccessMsg('');

    if (!customerName.trim()) {
      setErrorMsg('Please enter your full name.');
      nameInputRef.current?.focus();
      return;
    }
    if (!phoneNumber.trim()) {
      setErrorMsg('Please enter your phone number.');
      phoneInputRef.current?.focus();
      return;
    }

    setSubmitting(true);
    try {
      const booking = await confirmBooking(activeHold.bookingId, {
        customer_name: customerName.trim(),
        phone_number: phoneNumber.trim(),
      });
      setActiveHold(null);
      setSelectedSeats([]);
      setCustomerName('');
      setPhoneNumber('');
      setSuccessMsg(
        `Booking #${booking.id} confirmed for ${booking.seats.join(', ')} (${booking.show_details.movie_name}).`
      );
      await loadSeats(selectedShowId);
    } catch (err) {
      if (err.status === 410) {
        setActiveHold(null);
        setSelectedSeats([]);
        setErrorMsg('Hold expired — seats have been released.');
      } else {
        setErrorMsg(err.message || 'Could not complete booking.');
      }
      await loadSeats(selectedShowId);
    } finally {
      setSubmitting(false);
    }
  }

  const displayedSeats = activeHold ? activeHold.seats : selectedSeats;

  return (
    <div className="booking-layout">
      <section className="card" aria-labelledby="select-show-heading">
        <h2 id="select-show-heading" className="section-title">
          1. Select Theatre &amp; Show
        </h2>

        {theatresLoading ? (
          <p className="muted-text" role="status">
            Loading theatres...
          </p>
        ) : theatres.length === 0 ? (
          <p className="muted-text">
            No theatres found. Seed the database or add a theatre in the backend.
          </p>
        ) : (
          <div className="selector-stack">
            <div>
              <span className="field-label">Theatre</span>
              <div className="pill-group" role="group" aria-label="Select a theatre">
                {theatres.map((theatre) => {
                  const active = String(theatre.id) === selectedTheatreId;
                  return (
                    <button
                      key={theatre.id}
                      type="button"
                      className={`choice-pill ${active ? 'active' : ''}`}
                      aria-pressed={active}
                      onClick={() => handleTheatreChange(String(theatre.id))}
                    >
                      <span className="choice-primary">{theatre.name}</span>
                      <span className="choice-secondary">
                        {theatre.location} · {theatre.total_rows}×{theatre.seats_per_row}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <span className="field-label">Showtime</span>
              {showsLoading ? (
                <p className="muted-text" role="status">
                  Loading shows...
                </p>
              ) : shows.length === 0 ? (
                <p className="muted-text">
                  No shows scheduled for this theatre yet. Add one in the Admin tab.
                </p>
              ) : (
                <div className="pill-group" role="group" aria-label="Select a show">
                  {shows.map((show) => {
                    const active = String(show.id) === selectedShowId;
                    return (
                      <button
                        key={show.id}
                        type="button"
                        className={`choice-pill ${active ? 'active' : ''}`}
                        aria-pressed={active}
                        onClick={() => handleShowChange(String(show.id))}
                      >
                        <span className="choice-primary">{show.movie_name}</span>
                        <span className="choice-secondary">
                          {show.show_date} · {formatTime(show.start_time)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      {selectedShowId && (
        <div className="seat-and-form-grid">
          <section aria-labelledby="seat-map-heading">
            <h2 id="seat-map-heading" className="section-title">
              2. Choose Your Seats
            </h2>
            <SeatMap
              theatre={seatData?.theatre}
              bookedSeats={seatData?.booked_seats || []}
              heldSeats={seatData?.held_seats || []}
              selectedSeats={selectedSeats}
              onToggleSeat={handleToggleSeat}
              loading={seatsLoading}
            />
          </section>

          <section className="card booking-summary-card" aria-labelledby="booking-form-heading">
            <h2 id="booking-form-heading" className="section-title">
              3. {activeHold ? 'Complete Checkout' : 'Review & Hold Seats'}
            </h2>

            {seatData?.show && (
              <div className="show-summary-box">
                <p className="summary-movie">{seatData.show.movie_name}</p>
                <p className="summary-meta">
                  {seatData.theatre.name} ({seatData.theatre.location})
                </p>
                <p className="summary-meta">
                  {seatData.show.show_date} at {formatTime(seatData.show.start_time)}
                </p>
              </div>
            )}

            <div className="selected-seats-box">
              <div className="selected-seats-header">
                <span>{activeHold ? 'Held Seats' : 'Selected Seats'}</span>
                <span className="count-badge">{displayedSeats.length}</span>
              </div>
              {displayedSeats.length === 0 ? (
                <p className="muted-text">Click available seats on the map to select them.</p>
              ) : (
                <div className="seat-tag-list">
                  {displayedSeats.map((seat) => (
                    <span key={seat} className="seat-tag">
                      {seat}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {activeHold && (
              <div className="banner countdown-banner" role="status" aria-live="polite">
                Seats held for <strong>{formatCountdown(remainingSeconds)}</strong> — confirm
                before timer expires
              </div>
            )}

            {errorMsg && (
              <div className="banner banner-error" role="alert">
                {errorMsg}
              </div>
            )}
            {successMsg && (
              <div className="banner banner-success" role="status" aria-live="polite">
                {successMsg}
              </div>
            )}

            {!activeHold ? (
              <button
                type="button"
                className="btn btn-primary btn-full"
                disabled={submitting}
                onClick={handleProceedToCheckout}
              >
                {submitting
                  ? 'Holding Seats...'
                  : `Proceed to Checkout${
                      selectedSeats.length > 0 ? ` (${selectedSeats.length})` : ''
                    }`}
              </button>
            ) : (
              <form onSubmit={handleConfirmSubmit} noValidate className="stack-form">
                <div className="form-group">
                  <label htmlFor={nameId}>
                    Customer Name <span aria-hidden="true">*</span>
                  </label>
                  <input
                    ref={nameInputRef}
                    id={nameId}
                    name="customer_name"
                    type="text"
                    autoComplete="name"
                    placeholder="e.g. Jane Doe"
                    value={customerName}
                    onChange={(e) => {
                      setCustomerName(e.target.value);
                      if (errorMsg) setErrorMsg('');
                    }}
                    required
                  />
                </div>

                <div className="form-group">
                  <label htmlFor={phoneId}>
                    Phone Number <span aria-hidden="true">*</span>
                  </label>
                  <input
                    ref={phoneInputRef}
                    id={phoneId}
                    name="phone_number"
                    type="tel"
                    inputMode="tel"
                    autoComplete="tel"
                    placeholder="e.g. 5551234567"
                    value={phoneNumber}
                    onChange={(e) => {
                      setPhoneNumber(e.target.value);
                      if (errorMsg) setErrorMsg('');
                    }}
                    required
                  />
                </div>

                <div className="checkout-actions">
                  <button
                    type="submit"
                    className="btn btn-primary btn-full"
                    disabled={submitting}
                  >
                    {submitting
                      ? 'Confirming...'
                      : `Confirm Booking (${activeHold.seats.length})`}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-full"
                    disabled={submitting}
                    onClick={handleReleaseHold}
                  >
                    Cancel / Change Seats
                  </button>
                </div>
              </form>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
