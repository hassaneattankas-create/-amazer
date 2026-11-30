import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Revendre sans stock | AMAZER",
  description: "Revendez les produits des boutiques AMAZER à votre prix, sans stock, et gardez la marge.",
  alternates: { canonical: "/revendre" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
