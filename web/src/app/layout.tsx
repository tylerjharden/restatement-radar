import type { ReactNode } from "react";
import type { Metadata } from "next";
import { IBM_Plex_Serif, Inter, JetBrains_Mono, Space_Grotesk, Geist } from "next/font/google";
import "./globals.css";
import "./v2.css";
import { TooltipProvider } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

const geist = Geist({subsets:['latin'],variable:'--font-sans'});

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ui-next",
  display: "block",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono-next",
  display: "block",
});

const display = Space_Grotesk({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-display-next",
  display: "block",
});

const serif = IBM_Plex_Serif({
  subsets: ["latin"],
  weight: ["400"],
  variable: "--font-serif-next",
  display: "block",
});

export const metadata: Metadata = {
  title: "Restatement Radar",
  description: "Silent footnote drift across SEC filings, before the Item 4.02.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-app="rr" data-theme="dark" className={cn(inter.variable, mono.variable, display.variable, serif.variable, geist.variable)}>
      <body>
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
