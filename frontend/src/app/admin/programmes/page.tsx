"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Handshake, Printer } from "lucide-react";

import { Accordion, AccordionItem } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { getApiErrorMessage } from "@/lib/api-error";
import { formatXOF } from "@/lib/currency";
import { getProgramReport, listPrograms, searchProgramVendors, setVendorProgram } from "@/services/admin-program-service";
import type { ProgramReport, ProgramVendor } from "@/types/admin-program";

const INPUT = "mt-1 h-11 w-full rounded-field border border-border bg-card px-3 text-sm text-ink-900";

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function monthLabel(month: string): string {
  return new Date(`${month}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
}

/** Fichier lisible par Excel (séparateur « ; », accents conservés). */
function downloadCsv(report: ProgramReport) {
  const head = ["Entreprise", "Ville", "Type", "Formule", "Inscrite le", "Produits en ligne", "Visites", "Contacts", "Commandes", "Commandes livrées", "Ventes livrées (FCFA)", "Clients"];
  const lines = report.rows.map((r) => [r.business_name, r.city, r.activity_type, r.formula, r.joined_on, r.products_online, r.views, r.contacts, r.orders, r.orders_delivered, Math.round(r.sales_delivered), r.customers]);
  lines.push(["TOTAL", "", "", "", "", report.products_online, report.views, report.contacts, report.orders, report.orders_delivered, Math.round(report.sales_delivered), ""]);
  const csv = [head, ...lines].map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(";")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `rapport_${report.tag}_${report.month}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

function VendorLine({ vendor, tag }: { vendor: ProgramVendor; tag: string }) {
  const queryClient = useQueryClient();
  const inProgram = vendor.program_tag === tag;
  const change = useMutation({
    mutationFn: () => setVendorProgram(vendor.vendor_id, inProgram ? null : tag),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin-programmes"] }),
  });
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 border-b border-border py-2 last:border-0">
      <span className="text-sm text-ink-900">
        <strong>{vendor.business_name}</strong> · {vendor.city}
        {vendor.program_tag && !inProgram ? <span className="text-ink-600"> (programme {vendor.program_tag})</span> : null}
      </span>
      <Button type="button" variant="outline" disabled={change.isPending} onClick={() => change.mutate()} className="h-11">
        {change.isPending ? "…" : inProgram ? "Retirer" : "Ajouter"}
      </Button>
      {change.isError ? (
        <p role="alert" className="w-full text-sm text-danger">
          {getApiErrorMessage(change.error, "Modification impossible.")}
        </p>
      ) : null}
    </li>
  );
}

/** Programmes partenaires : vendeurs rattachés et rapport mensuel à transmettre au partenaire. */
export default function AdminProgramsPage() {
  const [tag, setTag] = useState("FONAP");
  const [month, setMonth] = useState(currentMonth);
  const [search, setSearch] = useState("");
  const cleanTag = tag.trim().toUpperCase();

  const programs = useQuery({ queryKey: ["admin-programmes", "list"], queryFn: listPrograms, retry: false });
  const members = useQuery({
    queryKey: ["admin-programmes", "members", cleanTag],
    queryFn: () => searchProgramVendors({ tag: cleanTag }),
    enabled: cleanTag.length > 0,
    retry: false,
  });
  const found = useQuery({
    queryKey: ["admin-programmes", "search", search.trim()],
    queryFn: () => searchProgramVendors({ q: search.trim() }),
    enabled: search.trim().length >= 2,
    retry: false,
  });
  const report = useQuery({
    queryKey: ["admin-programmes", "report", cleanTag, month],
    queryFn: () => getProgramReport(cleanTag, month),
    enabled: cleanTag.length > 0,
    retry: false,
  });
  const data = report.data;

  return (
    <section className="space-y-4">
      <header className="print:hidden">
        <h1 className="flex items-center gap-2 text-2xl font-semibold text-ink-900">
          <Handshake className="h-6 w-6 text-brand-600" aria-hidden="true" />
          Programmes partenaires
        </h1>
        <p className="mt-1 text-sm text-ink-600">
          Rattachez les entreprises d&apos;un partenariat (par exemple FONAP), puis sortez le rapport du mois : produits en ligne, visites,
          commandes et ventes. À télécharger pour Excel ou à imprimer en PDF.
        </p>
      </header>

      <div className="grid max-w-xl gap-3 sm:grid-cols-2 print:hidden">
        <label className="text-sm font-medium text-ink-800">
          Programme
          <input value={tag} onChange={(event) => setTag(event.target.value)} list="programmes" className={INPUT} />
          <datalist id="programmes">
            {(programs.data ?? []).map((p) => (
              <option key={p.tag} value={p.tag} />
            ))}
          </datalist>
        </label>
        <label className="text-sm font-medium text-ink-800">
          Mois du rapport
          <input type="month" value={month} onChange={(event) => event.target.value && setMonth(event.target.value)} className={INPUT} />
        </label>
      </div>

      <Accordion defaultOpen={["rapport"]} className="space-y-3">
        <AccordionItem
          id="membres"
          headingLevel={2}
          title="Entreprises du programme"
          description="Ajouter ou retirer des entreprises"
          meta={members.data ? `${members.data.length} entreprise${members.data.length > 1 ? "s" : ""}` : undefined}
        >
          <div className="print:hidden">
            <label className="block text-sm font-medium text-ink-800">
              Chercher une entreprise à ajouter (nom ou ville)
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Ex. Sita tech" className={INPUT} />
            </label>
            {found.data && found.data.length ? (
              <ul className="mt-2">
                {found.data.map((v) => (
                  <VendorLine key={`f-${v.vendor_id}`} vendor={v} tag={cleanTag} />
                ))}
              </ul>
            ) : search.trim().length >= 2 && found.isSuccess ? (
              <p className="mt-2 text-sm text-ink-600">Aucune entreprise trouvée.</p>
            ) : null}
            <h3 className="mt-4 text-sm font-semibold text-ink-900">Déjà dans le programme</h3>
            {members.data && members.data.length ? (
              <ul className="mt-1">
                {members.data.map((v) => (
                  <VendorLine key={`m-${v.vendor_id}`} vendor={v} tag={cleanTag} />
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-sm text-ink-600">Aucune entreprise pour le moment : cherchez-en une ci-dessus.</p>
            )}
          </div>
        </AccordionItem>

        <AccordionItem
          id="rapport"
          headingLevel={2}
          title={`Rapport ${cleanTag || ""} – ${monthLabel(month)}`}
          description="Chiffres du mois, entreprise par entreprise"
        >
          {report.isPending ? (
            <div className="h-24 animate-pulse rounded-card bg-surface-2" aria-hidden="true" />
          ) : report.isError ? (
            <div role="alert" className="text-sm text-danger">
              {getApiErrorMessage(report.error, "Rapport impossible à charger.")}{" "}
              <Button type="button" variant="outline" className="ml-2" onClick={() => void report.refetch()}>
                Réessayer
              </Button>
            </div>
          ) : data && data.rows.length ? (
            <div className="space-y-4">
              <p className="hidden text-lg font-semibold text-ink-900 print:block">
                AMAZER – Rapport du programme {data.tag} – {monthLabel(data.month)}
              </p>
              <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                {[
                  ["Entreprises", data.vendors],
                  ["Boutiques actives (5 produits et plus)", data.active_shops],
                  ["Produits en ligne", data.products_online],
                  ["Visites des boutiques", data.views],
                  ["Contacts (appel, WhatsApp)", data.contacts],
                  ["Commandes", data.orders],
                  ["Commandes livrées", data.orders_delivered],
                  ["Entreprises avec au moins une commande", data.vendors_with_order],
                ].map(([label, value]) => (
                  <div key={String(label)} className="rounded-card border border-border p-3">
                    <dt className="text-ink-600">{label}</dt>
                    <dd className="text-lg font-semibold text-ink-900">{value}</dd>
                  </div>
                ))}
              </dl>
              <p className="text-sm text-ink-800">
                Ventes livrées du mois : <strong>{formatXOF(data.sales_delivered)}</strong>
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-ink-600">
                    <tr>
                      {["Entreprise", "Formule", "Produits", "Visites", "Contacts", "Commandes", "Livrées", "Ventes livrées", "Clients"].map((h) => (
                        <th key={h} scope="col" className="border-b border-border py-2 pr-3 font-medium">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.rows.map((r) => (
                      <tr key={r.vendor_id} className="border-b border-border">
                        <td className="py-2 pr-3 text-ink-900">
                          {r.business_name}
                          <span className="block text-ink-600">{r.city}</span>
                        </td>
                        <td className="py-2 pr-3">{r.formula}</td>
                        <td className="py-2 pr-3">{r.products_online}</td>
                        <td className="py-2 pr-3">{r.views}</td>
                        <td className="py-2 pr-3">{r.contacts}</td>
                        <td className="py-2 pr-3">{r.orders}</td>
                        <td className="py-2 pr-3">{r.orders_delivered}</td>
                        <td className="py-2 pr-3">{formatXOF(r.sales_delivered)}</td>
                        <td className="py-2 pr-3">{r.customers}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap gap-2 print:hidden">
                <Button type="button" onClick={() => downloadCsv(data)} className="h-11 bg-brand-600 text-white hover:bg-brand-700">
                  <Download className="mr-2 h-4 w-4" aria-hidden="true" />
                  Télécharger pour Excel
                </Button>
                <Button type="button" variant="outline" onClick={() => window.print()} className="h-11">
                  <Printer className="mr-2 h-4 w-4" aria-hidden="true" />
                  Imprimer ou enregistrer en PDF
                </Button>
              </div>
              <p className="text-xs text-ink-600">
                Visites et contacts : compteurs des vitrines. Commandes : passées dans le mois (annulées exclues). Ventes livrées : montant des
                commandes reçues par les clients.
              </p>
            </div>
          ) : (
            <p className="text-sm text-ink-700">
              Aucune entreprise dans ce programme. Ouvrez « Entreprises du programme » et ajoutez-les : le rapport se remplit tout seul.
            </p>
          )}
        </AccordionItem>
      </Accordion>
    </section>
  );
}
