import Image from "next/image";

type BrandLogoProps = {
  placement: "header" | "footer";
  isDark?: boolean;
};

export default function BrandLogo({ placement, isDark = false }: BrandLogoProps) {
  const src = isDark ? "/assets/blackw.png" : "/assets/whorizental.png";

  return (
    <span className={`brand-lockup brand-lockup-${placement}`}>
      <span className="brand-image">
        <Image
          src={src}
          alt="TechGaule — Nepal Cybersecurity Community"
          width={200}
          height={60}
          className="h-9 w-auto max-w-[180px] object-contain shrink-0 select-none"
          priority={placement === "header"}
          sizes={placement === "header" ? "165px" : "190px"}
        />
      </span>
      <span className="brand-tagline">Gaule ko Soch, Hacker ko Approach.</span>
    </span>
  );
}
