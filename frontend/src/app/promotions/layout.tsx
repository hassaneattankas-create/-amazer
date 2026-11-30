import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Promotions | AMAZER",
  description: "Les promotions des boutiques et des restaurants sur AMAZER, avec paiement contrôlé et livraison au Niger.",
  alternates: { canonical: "/promotions" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
