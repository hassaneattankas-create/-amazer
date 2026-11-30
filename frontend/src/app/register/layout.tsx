import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Créer un compte | AMAZER",
  description: "Créez votre compte AMAZER pour commander, réserver ou ouvrir votre boutique en ligne.",
  alternates: { canonical: "/register" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
