import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Avis des clients | AMAZER",
  description: "Les avis des clients sur les boutiques, restaurants et services d'AMAZER.",
  alternates: { canonical: "/avis" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
