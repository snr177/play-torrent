/** Starting the guided tour (components/Tour.tsx) from anywhere, e.g. Settings. */
export const TOUR_DONE_KEY = 'pt.tour.done'
export const TOUR_START_EVENT = 'pt-tour'

export function startTour() {
  window.dispatchEvent(new Event(TOUR_START_EVENT))
}
