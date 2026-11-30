import type { Metadata } from "next";
import type { ReactNode } from "react";

type Props = { params: Promise<{ slug: string }> };

/** Adresse officielle de la page (évite les doublons signalés par Google). */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  return { alternates: { canonical: `/category/${encodeURIComponent(slug)}` } };
}

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
