import { useEffect, useState } from 'react';
import { fetchTheatres } from './api';
import AdminView from './components/AdminView';
import BookingView from './components/BookingView';
import MyBookingsView from './components/MyBookingsView';

const TABS = [
  { id: 'book', label: 'Book Seats' },
  { id: 'bookings', label: 'My Bookings' },
  { id: 'admin', label: 'Admin' },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('book');
  const [theatres, setTheatres] = useState([]);
  const [theatresLoading, setTheatresLoading] = useState(true);
  const [globalError, setGlobalError] = useState('');

  // bumped by MyBookings/Admin so Book Seats knows to reload shows or seats
  const [showRefreshKey, setShowRefreshKey] = useState(0);
  const [seatRefreshKey, setSeatRefreshKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setTheatresLoading(true);
    fetchTheatres()
      .then((data) => {
        if (!cancelled) {
          setTheatres(data);
          setGlobalError('');
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setGlobalError(
            err.message || 'Unable to connect to the booking server.'
          );
        }
      })
      .finally(() => {
        if (!cancelled) setTheatresLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="app-shell">
      <header className="top-nav">
        <div className="top-nav-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              🎬
            </span>
            <div>
              <h1 className="brand-title">CineReserve</h1>
              <p className="brand-subtitle">Theatre Seat Booking</p>
            </div>
          </div>

          <nav className="nav-tabs" aria-label="Main navigation">
            {TABS.map((tab) => {
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  className={`nav-tab ${isActive ? 'active' : ''}`}
                  aria-current={isActive ? 'page' : undefined}
                  onClick={() => setActiveTab(tab.id)}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="main-content">
        {globalError && (
          <div className="banner banner-error" role="alert">
            {globalError}
          </div>
        )}

        {activeTab === 'book' && (
          <BookingView
            theatres={theatres}
            theatresLoading={theatresLoading}
            showRefreshKey={showRefreshKey}
            seatRefreshKey={seatRefreshKey}
          />
        )}

        {activeTab === 'bookings' && (
          <MyBookingsView
            onBookingCancelled={() => setSeatRefreshKey((k) => k + 1)}
          />
        )}

        {activeTab === 'admin' && (
          <AdminView
            theatres={theatres}
            theatresLoading={theatresLoading}
            onShowCreated={() => setShowRefreshKey((k) => k + 1)}
          />
        )}
      </main>
    </div>
  );
}
