export function Snowfall() {
  const flakes = Array.from({ length: 28 }, (_, index) => ({
    left: (index * 37.7 + 11) % 100,
    delay: ((index * 0.83) % 9).toFixed(2),
    duration: 8 + (index % 7),
    size: 7 + (index % 5) * 2,
    opacity: 0.35 + (index % 4) * 0.12,
  }));

  return (
    <div className="snowfall" aria-hidden>
      {flakes.map((flake, index) => (
        <span
          key={index}
          className="snowflake"
          style={{
            left: `${flake.left}%`,
            animationDelay: `${flake.delay}s`,
            animationDuration: `${flake.duration}s`,
            fontSize: `${flake.size}px`,
            opacity: flake.opacity,
          }}
        >
          ❄
        </span>
      ))}
    </div>
  );
}
