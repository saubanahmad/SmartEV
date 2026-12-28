import React from 'react';

interface Props {
  evId: string;
  className?: string;
}

const VEHICLE_ASSETS: Record<string, { src: string; name: string }> = {
  'ev-lahore-1': {
    src: '/vehicles/ioniq-5-n.png',
    name: 'Hyundai Ioniq 5 N',
  },
  'ev-lahore-2': {
    src: '/vehicles/byd-seal.png',
    name: 'BYD Seal EV',
  },
  'ev-lahore-3': {
    src: '/vehicles/byd-atto-3.png',
    name: 'BYD Atto 3',
  },
};

export function getEvDisplayName(evId: string, fallback?: string): string {
  return VEHICLE_ASSETS[evId]?.name ?? fallback ?? evId;
}

export const EvIllustration: React.FC<Props> = ({ evId, className = 'w-full h-28' }) => {
  const asset = VEHICLE_ASSETS[evId] ?? VEHICLE_ASSETS['ev-lahore-1'];

  return (
    <div className={`relative flex items-center justify-center overflow-hidden ${className}`}>
      <div
        className="pointer-events-none absolute inset-x-4 bottom-1 h-3 rounded-full bg-emerald-500/15 blur-md"
        aria-hidden="true"
      />
      <img
        src={asset.src}
        alt={asset.name}
        className="relative z-10 h-full w-full object-contain drop-shadow-[0_6px_12px_rgba(0,0,0,0.65)] select-none"
        loading="eager"
      />
    </div>
  );
};
