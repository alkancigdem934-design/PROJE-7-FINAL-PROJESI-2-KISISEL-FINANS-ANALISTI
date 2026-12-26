import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "AI Finance Agent — Kişisel Finans ve Harcama Analiz Platformu",
    template: "%s | AI Finance Agent",
  },
  description:
    "Doğal dildeki gelir ve giderlerinizi deterministik finans motoru ve çok ajanlı yapay zekâ iş akışıyla analiz eden Türkçe kişisel finans farkındalık platformu.",
  applicationName: "AI Finance Agent",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr" className={inter.variable}>
      <body className="min-h-screen font-sans bg-[#F8FAFC] text-slate-900 antialiased">
        {children}
      </body>
    </html>
  );
}
