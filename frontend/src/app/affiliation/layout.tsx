import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Affiliation | AMAZER",
  description: "Recommandez AMAZER à des commerçants et à des clients et gagnez une part de leurs abonnements et des bonus.",
  alternates: { canonical: "/affiliation" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
