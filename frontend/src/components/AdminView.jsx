import { useEffect, useId, useRef, useState } from 'react';
import { createShow } from '../api';

export default function AdminView({ theatres, theatresLoading, onShowCreated }) {
  const [theatreId, setTheatreId] = useState('');
  const [movieName, setMovieName] = useState('');
  const [showDate, setShowDate] = useState('');
  const [startTime, setStartTime] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const theatreSelectId = useId();
  const movieInputId = useId();
  const dateInputId = useId();
  const timeInputId = useId();

  const movieInputRef = useRef(null);
  const dateInputRef = useRef(null);
  const timeInputRef = useRef(null);

  useEffect(() => {
    if (theatres.length > 0 && !theatreId) {
      setTheatreId(String(theatres[0].id));
    }
  }, [theatres, theatreId]);

  async function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');

    if (!theatreId) {
      setErrorMsg('Please select a theatre.');
      return;
    }
    if (!movieName.trim()) {
      setErrorMsg('Please enter a movie name.');
      movieInputRef.current?.focus();
      return;
    }
    if (!showDate) {
      setErrorMsg('Please select a show date.');
      dateInputRef.current?.focus();
      return;
    }
    if (!startTime) {
      setErrorMsg('Please select a start time.');
      timeInputRef.current?.focus();
      return;
    }

    setSubmitting(true);
    try {
      const created = await createShow({
        theatre: Number(theatreId),
        movie_name: movieName.trim(),
        show_date: showDate,
        start_time: startTime,
      });
      setSuccessMsg(
        `Show "${created.movie_name}" scheduled at ${created.theatre_name} on ${created.show_date} at ${created.start_time.slice(0, 5)}.`
      );
      setMovieName('');
      setShowDate('');
      setStartTime('');
      // tell App a new show was added so Book Seats refreshes its list
      onShowCreated?.();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create show.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="narrow-container">
      <section className="card" aria-labelledby="admin-create-show-heading">
        <h2 id="admin-create-show-heading" className="section-title">
          Admin — Schedule a New Show
        </h2>
        <p className="muted-text">
          Add a new movie screening slot to any theatre. Duplicate slots for the same
          theatre, date, and start time are automatically prevented.
        </p>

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

        {theatresLoading ? (
          <p className="muted-text" role="status">
            Loading theatres...
          </p>
        ) : (
          <form onSubmit={handleSubmit} noValidate className="stack-form">
            <div className="form-group">
              <label htmlFor={theatreSelectId}>
                Theatre <span aria-hidden="true">*</span>
              </label>
              <select
                id={theatreSelectId}
                name="theatre"
                value={theatreId}
                onChange={(e) => {
                  setTheatreId(e.target.value);
                  if (errorMsg) setErrorMsg('');
                }}
                required
              >
                {theatres.map((theatre) => (
                  <option key={theatre.id} value={theatre.id}>
                    {theatre.name} ({theatre.location}) — {theatre.total_rows}×
                    {theatre.seats_per_row}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor={movieInputId}>
                Movie Name <span aria-hidden="true">*</span>
              </label>
              <input
                ref={movieInputRef}
                id={movieInputId}
                name="movie_name"
                type="text"
                placeholder="e.g. Blade Runner 2049"
                value={movieName}
                onChange={(e) => {
                  setMovieName(e.target.value);
                  if (errorMsg) setErrorMsg('');
                }}
                required
              />
            </div>

            <div className="two-col-row">
              <div className="form-group">
                <label htmlFor={dateInputId}>
                  Show Date <span aria-hidden="true">*</span>
                </label>
                <input
                  ref={dateInputRef}
                  id={dateInputId}
                  name="show_date"
                  type="date"
                  value={showDate}
                  onChange={(e) => {
                    setShowDate(e.target.value);
                    if (errorMsg) setErrorMsg('');
                  }}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor={timeInputId}>
                  Start Time <span aria-hidden="true">*</span>
                </label>
                <input
                  ref={timeInputRef}
                  id={timeInputId}
                  name="start_time"
                  type="time"
                  value={startTime}
                  onChange={(e) => {
                    setStartTime(e.target.value);
                    if (errorMsg) setErrorMsg('');
                  }}
                  required
                />
              </div>
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting || theatres.length === 0}
            >
              {submitting ? 'Creating Show...' : 'Create Show'}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
