import { useState } from "react";

/**
 * Thumbnail grid with per-item failure isolation.
 *
 * FR-018: one missing or unreadable object shows a placeholder while the rest of
 * the gallery still renders. A broken image must never take down the page.
 */
function GridImage({ item }) {
  const [broken, setBroken] = useState(false);

  return (
    <figure>
      {broken ? (
        <div className="placeholder">image unavailable</div>
      ) : (
        <img
          src={item.thumbnail_url}
          alt={item.car_model || "dataset image"}
          loading="lazy"
          onError={() => setBroken(true)}
        />
      )}
      <figcaption>{item.split}</figcaption>
    </figure>
  );
}

export default function ImageGrid({ items }) {
  if (!items?.length) {
    return <div className="empty-state">No images to show.</div>;
  }

  return (
    <div className="image-grid">
      {items.map((item) => (
        <GridImage key={item.image_id} item={item} />
      ))}
    </div>
  );
}
