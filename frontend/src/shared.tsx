import React, { useEffect, useRef } from "react";
import {
  CircleCheck,
  CircleDashed,
  CircleDot,
  X,
  AlertTriangle,
  ShieldCheck,
} from "lucide-react";
import { fixLabel, verdictNames } from "./presentation.mjs";
import type { Fix, Verdict } from "./types";
export { verdictNames };
export const order: Verdict[] = ["READY_TO_UPDATE", "PARTIAL", "STILL_WAITING"];
export const icons = {
  READY_TO_UPDATE: CircleCheck,
  PARTIAL: CircleDot,
  STILL_WAITING: CircleDashed,
};
export function VerdictChip({ value }: { value: Verdict }) {
  const Icon = icons[value];
  return (
    <span className={"pill " + value}>
      <Icon size={13} />
      {verdictNames[value]}
    </span>
  );
}
export function FixChip({ value }: { value: Fix }) {
  return (
    <span className={"fix " + value}>
      <i />
      {fixLabel(value)}
    </span>
  );
}
export const date = (v: string, time = false) =>
  !Number.isFinite(Date.parse(v))
    ? "Unknown date"
    : new Intl.DateTimeFormat("en-US", {
        month: "short",
        day: "numeric",
        ...(time ? { hour: "2-digit", minute: "2-digit" } : {}),
      }).format(new Date(v));
export function ErrorBar({ msg }: { msg: string }) {
  return (
    <div role="alert" className="error">
      <AlertTriangle size={17} />
      {msg}
    </div>
  );
}
export function Modal({
  title,
  close,
  children,
  locked = false,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
  locked?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        if (!locked) close();
      }}
    >
      <div className="modalhead">
        <div>
          <span className="eyebrow">
            <ShieldCheck size={13} /> REVIEW WORKSPACE
          </span>
          <h2>{title}</h2>
        </div>
        <button
          className="iconbtn"
          disabled={locked}
          aria-label="Close review"
          onClick={close}
        >
          <X size={19} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
