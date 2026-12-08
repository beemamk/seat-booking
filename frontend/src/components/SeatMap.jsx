export default function SeatMap({
  theatre,
  bookedSeats,
  heldSeats = [],
  selectedSeats,
  onToggleSeat,
  loading,
}) {
  if (!theatre) {
    return null;
  }

  // use row_labels from the API, or build A-Z from total_rows as a fallback
  const rowLabels =
    theatre.row_labels && theatre.row_labels.length > 0
      ? theatre.row_labels
      : Array.from({ length: theatre.total_rows }, (_, idx) =>
          String.fromCharCode(65 + idx)
        );

  const seatNumbers = Array.from(
    { length: theatre.seats_per_row },
    (_, idx) => idx + 1
  );

  const bookedSet = new Set(bookedSeats);
  const heldSet = new Set(heldSeats);
  const selectedSet = new Set(selectedSeats);

  return (
    <div className="seat-map-card">
      <div className="screen-wrapper" aria-hidden="true">
        <div className="screen-arc" />
        <span className="screen-label">SCREEN THIS WAY</span>
      </div>

      <div className="seat-legend" aria-label="Seat status legend">
        <span className="legend-item">
          <span className="legend-swatch available" aria-hidden="true" />
          Available
        </span>
        <span className="legend-item">
          <span className="legend-swatch selected" aria-hidden="true" />
          Selected
        </span>
        <span className="legend-item">
          <span className="legend-swatch held" aria-hidden="true" />
          Held
        </span>
        <span className="legend-item">
          <span className="legend-swatch booked" aria-hidden="true" />
          Booked
        </span>
      </div>

      {loading ? (
        <p className="muted-text" role="status">
          Loading seat map...
        </p>
      ) : (
        <div
          className="seat-grid-scroll"
          role="group"
          aria-label={`Seat map for ${theatre.name}`}
        >
          <div className="seat-grid">
            {rowLabels.map((rowLabel) => (
              <div key={rowLabel} className="seat-row">
                <span className="row-label" aria-hidden="true">
                  {rowLabel}
                </span>
                <div className="row-seats">
                  {seatNumbers.map((num) => {
                    const seatCode = `${rowLabel}${num}`;
                    const isBooked = bookedSet.has(seatCode);
                    const isHeld = !isBooked && heldSet.has(seatCode);
                    const isUnavailable = isBooked || isHeld;
                    const isSelected = !isUnavailable && selectedSet.has(seatCode);

                    let statusText = 'Available';
                    if (isBooked) statusText = 'Booked';
                    else if (isHeld) statusText = 'Held';
                    else if (isSelected) statusText = 'Selected';

                    return (
                      <button
                        key={seatCode}
                        type="button"
                        className={`seat-btn ${
                          isBooked
                            ? 'booked'
                            : isHeld
                            ? 'held'
                            : isSelected
                            ? 'selected'
                            : 'available'
                        }`}
                        disabled={isUnavailable}
                        aria-pressed={isSelected}
                        aria-label={`Row ${rowLabel} Seat ${num}, ${statusText}`}
                        onClick={() => onToggleSeat(seatCode)}
                      >
                        {isBooked ? '×' : num}
                      </button>
                    );
                  })}
                </div>
                <span className="row-label" aria-hidden="true">
                  {rowLabel}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
