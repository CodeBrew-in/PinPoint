import type { InputHTMLAttributes } from 'react';

export function Input({
  label,
  className = '',
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  return (
    <label className="block">
      {label && <span className="label mb-1 block">{label}</span>}
      <input
        {...props}
        className={`w-full rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] px-3 py-2 text-[15px] text-white placeholder:text-white/60 focus:shadow-stamp ${className}`}
      />
    </label>
  );
}
