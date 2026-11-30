import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Vendre en ligne | AMAZER",
  description: "Ouvrez votre boutique en ligne sur AMAZER : commencez gratuitement, le client paie avant, AMAZER livre.",
  alternates: { canonical: "/vendre" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
