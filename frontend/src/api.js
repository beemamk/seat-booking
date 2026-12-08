// strip trailing slash so paths join cleanly
const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/+$/, '');

export class ApiError extends Error {
  // keep the HTTP status so callers can tell 409 conflicts apart from validation errors
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  });

  let data = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    data = await response.json();
  }

  if (!response.ok) {
    // our backend sends {"error": "..."}, DRF defaults to "detail"
    const message =
      (data && (data.error || data.detail)) ||
      `Request failed with status ${response.status}.`;
    throw new ApiError(message, response.status);
  }

  return data;
}

export function fetchTheatres() {
  return request('/theatres/');
}

export function fetchTheatreShows(theatreId) {
  return request(`/theatres/${theatreId}/shows/`);
}

export function fetchShowSeats(showId) {
  return request(`/shows/${showId}/seats/`);
}

export function holdSeats(showId, seats) {
  return request(`/shows/${showId}/hold/`, {
    method: 'POST',
    body: JSON.stringify({ seats }),
  });
}

export function confirmBooking(bookingId, payload) {
  return request(`/bookings/${bookingId}/confirm/`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function releaseBooking(bookingId) {
  return request(`/bookings/${bookingId}/release/`, {
    method: 'POST',
  });
}

export function bookSeats(showId, payload) {
  return request(`/shows/${showId}/book/`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchBookingsByPhone(phone) {
  return request(`/bookings/?phone=${encodeURIComponent(phone)}`);
}

export function cancelBooking(bookingId) {
  return request(`/bookings/${bookingId}/cancel/`, {
    method: 'POST',
  });
}

export function createShow(payload) {
  return request('/shows/', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
