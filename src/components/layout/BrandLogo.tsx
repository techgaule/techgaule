import Image from "next/image";

type BrandLogoProps = {
  variant?: "horizontal" | "stacked" | "mark";
  theme?: "light" | "dark";
  alt?: string;
  className?: string;
};

const logoAssets = {
  horizontal: {
    light: { src: "/assets/brand/logo-light.png", width: 819, height: 215 },
    dark: { src: "/assets/brand/logo-dark.png", width: 709, height: 174 },
  },
  stacked: {
    light: { src: "/assets/brand/logo-stacked-light.png", width: 815, height: 483 },
    dark: { src: "/assets/brand/logo-stacked-dark.png", width: 616, height: 395 },
  },
  mark: {
    light: { src: "/assets/brand/favicon.png", width: 512, height: 512 },
    dark: { src: "/assets/brand/favicon.png", width: 512, height: 512 },
  },
} as const;

export default function BrandLogo({
  variant = "horizontal",
  theme = "light",
  alt = "TechGaule — Nepal Cybersecurity Community",
  className,
}: BrandLogoProps) {
  const asset = logoAssets[variant][theme];
  return (
    <Image
      className={`brand-logo${className ? ` ${className}` : ""}`}
      src={asset.src}
      alt={alt}
      width={asset.width}
      height={asset.height}
      priority={variant === "horizontal"}
    />
  );
}
