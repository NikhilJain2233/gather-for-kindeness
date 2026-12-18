import { useEffect, useState } from "react";

interface Piece {
  id: number;
  symbol: string;
  left: number;
  delay: number;
}

/** A short burst of falling snowflakes when a mission is completed. */
export function Celebration() {
  const [pieces, setPieces] = useState<Piece[]>([]);

  useEffect(() => {
    const symbols = ["❄", "✨", "🧣"];
    setPieces(
      Array.from({ length: 18 }, (_, id) => ({
        id,
        symbol: symbols[id % symbols.length] ?? "❄",
        left: Math.random() * 95,
        delay: Math.random() * 0.8,
      })),
    );
    const timer = window.setTimeout(() => setPieces([]), 3600);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-40 overflow-hidden">
      {pieces.map((piece) => (
        <span
          key={piece.id}
          className="absolute -top-8 animate-confetti-fall text-2xl"
          style={{ left: `${piece.left}%`, animationDelay: `${piece.delay}s` }}
        >
          {piece.symbol}
        </span>
      ))}
    </div>
  );
}
