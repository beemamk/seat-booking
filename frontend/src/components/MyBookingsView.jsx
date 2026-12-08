import { useId, useRef, useState } from 'react';
import { cancelBooking, fetchBookingsByPhone } from '../api';

function formatTime(timeStr) {
  if (!timeStr) return '';
  const [hoursStr, minutesStr] = timeStr.split(':');
  const hours = Number(hoursStr);
  const period = hours >= 12 ? 'PM' : 'AM';
  const displayHours = hours % 12 || 12;
  return `${displayHours}:${minutesStr} ${period}`;
}

export default function MyBookingsView({ onBookingCancelled }) {
  const [phone, setPhone] = useState('');
  const [bookings, setBookings] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  const [bookingToCancel, setBookingToCancel] = useState(null);
  const [cancellingId, setCancellingId] = useState(null);

  const phoneInputRef = useRef(null);
  const dialogRef = useRef(null);
  const searchInputId = useId();
  const dialogTitleId = useId();

  async function handleSearch(e) {
    e.preventDefault();
    setErrorMsg('');
    setStatusMsg('');

    const trimmed = phone.trim();
    if (!trimmed) {
      setErrorMsg('Please enter a phone number to look up bookings.');
      phoneInputRef.current?.focus();
      return;
    }

    setLoading(true);
    try {
      const data = await fetchBookingsByPhone(trimmed);
      setBookings(data);
      setHasSearched(true);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to fetch bookings.');
    } finally {
      setLoading(false);
    }
  }

  function openCancelDialog(booking) {
    setBookingToCancel(booking);
    dialogRef.current?.showModal();
  }

  function closeCancelDialog() {
    dialogRef.current?.close();
    setBookingToCancel(null);
  }

  async function confirmCancel() {
    if (!bookingToCancel) return;
    const targetId = bookingToCancel.id;
    setCancellingId(targetId);
    setErrorMsg('');
    setStatusMsg('');

    try {
      const updated = await cancelBooking(targetId);
      // update the card in place so the user sees CANCELLED without re-searching
      setBookings((prev) =>
        prev.map((item) => (item.id === targetId ? updated : item))
      );
      setStatusMsg(
        `Booking #${updated.id} has been cancelled and seats (${updated.seats.join(', ')}) are now released.`
      );
      closeCancelDialog();
      // let App know so the seat map refreshes if they switch back to Book Seats
      onBookingCancelled?.();
    } catch (err) {
      closeCancelDialog();
      setErrorMsg(err.message || 'Failed to cancel booking.');
    } finally {
      setCancellingId(null);
    }
  }

  return (
    <div className="narrow-container">
      <section className="card" aria-labelledby="my-bookings-heading">
        <h2 id="my-bookings-heading" className="section-title">
          Find Your Bookings
        </h2>
        <p className="muted-text">
          Enter the phone number used when booking to view or cancel reservations.
        </p>

        <search>
          <form onSubmit={handleSearch} noValidate className="inline-search-form">
            <div className="form-group flex-grow">
              <label htmlFor={searchInputId}>Phone Number</label>
              <input
                ref={phoneInputRef}
                id={searchInputId}
                name="phone"
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                placeholder="e.g. 5551234567"
                value={phone}
                onChange={(e) => {
                  setPhone(e.target.value);
                  if (errorMsg) setErrorMsg('');
                }}
                required
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Searching...' : 'Look Up Bookings'}
            </button>
          </form>
        </search>

        {errorMsg && (
          <div className="banner banner-error" role="alert">
            {errorMsg}
          </div>
        )}
        {statusMsg && (
          <div className="banner banner-success" role="status" aria-live="polite">
            {statusMsg}
          </div>
        )}

        {hasSearched && !loading && bookings.length === 0 && (
          <p className="muted-text empty-state">
            No bookings found for <strong>{phone.trim()}</strong>.
          </p>
        )}

        {bookings.length > 0 && (
          <ul className="bookings-list">
            {bookings.map((booking) => {
              const isConfirmed = booking.status === 'CONFIRMED';
              return (
                <li key={booking.id} className="booking-card">
                  <div className="booking-card-top">
                    <div>
                      <h3 className="booking-movie">
                        {booking.show_details?.movie_name}
                      </h3>
                      <p className="booking-meta">
                        {booking.theatre?.name} ({booking.theatre?.location})
                      </p>
                      <p className="booking-meta">
                        {booking.show_details?.show_date} at{' '}
                        {formatTime(booking.show_details?.start_time)}
                      </p>
                    </div>
                    <span
                      className={`status-badge ${
                        isConfirmed ? 'status-confirmed' : 'status-cancelled'
                      }`}
                    >
                      {booking.status}
                    </span>
                  </div>

                  <div className="booking-card-bottom">
                    <div>
                      <span className="field-label">Seats</span>
                      <div className="seat-tag-list">
                        {booking.seats.map((seat) => (
                          <span key={seat} className="seat-tag">
                            {seat}
                          </span>
                        ))}
                      </div>
                    </div>

                    {isConfirmed && (
                      <button
                        type="button"
                        className="btn btn-danger"
                        onClick={() => openCancelDialog(booking)}
                        disabled={cancellingId === booking.id}
                      >
                        Cancel Booking
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* native <dialog> gives us Esc-to-close and backdrop handling for free */}
      <dialog
        ref={dialogRef}
        aria-labelledby={dialogTitleId}
        className="confirm-dialog"
        onClose={() => setBookingToCancel(null)}
      >
        <h2 id={dialogTitleId} className="dialog-title">
          Cancel this booking?
        </h2>
        {bookingToCancel && (
          <p className="dialog-body">
            This will cancel booking #{bookingToCancel.id} for{' '}
            <strong>{bookingToCancel.show_details?.movie_name}</strong> and release
            seats <strong>{bookingToCancel.seats.join(', ')}</strong>.
          </p>
        )}
        <div className="dialog-actions">
          <button
            type="button"
            className="btn btn-secondary"
            autoFocus
            onClick={closeCancelDialog}
          >
            Keep Booking
          </button>
          <button
            type="button"
            className="btn btn-danger"
            disabled={cancellingId !== null}
            onClick={confirmCancel}
          >
            {cancellingId !== null ? 'Cancelling...' : 'Yes, Cancel Booking'}
          </button>
        </div>
      </dialog>
    </div>
  );
}
