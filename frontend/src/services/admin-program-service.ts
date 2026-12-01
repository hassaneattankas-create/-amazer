import { adminProxyRequest } from "@/lib/admin-proxy-client";
import type { ProgramReport, ProgramSummary, ProgramVendor } from "@/types/admin-program";

/** Programmes existants (nom et nombre de vendeurs rattachés). */
export async function listPrograms(): Promise<ProgramSummary[]> {
  return adminProxyRequest<ProgramSummary[]>({ url: "/admin/programmes", method: "GET" });
}

/** Vendeurs d'un programme, ou recherche par nom / ville pour en ajouter. */
export async function searchProgramVendors(params: { q?: string; tag?: string }): Promise<ProgramVendor[]> {
  return adminProxyRequest<ProgramVendor[]>({ url: "/admin/programmes/vendors", method: "GET", params });
}

/** Rattache un vendeur à un programme (null = le retirer). */
export async function setVendorProgram(vendorId: string, programTag: string | null): Promise<ProgramVendor> {
  return adminProxyRequest<ProgramVendor>({
    url: `/admin/programmes/vendors/${vendorId}`,
    method: "PUT",
    data: { program_tag: programTag },
  });
}

/** Rapport du mois (AAAA-MM) pour un programme. */
export async function getProgramReport(tag: string, month: string): Promise<ProgramReport> {
  return adminProxyRequest<ProgramReport>({ url: "/admin/programmes/report", method: "GET", params: { tag, month } });
}
