import Image from "next/image";

type BrandLogoProps = {
  placement: "header" | "footer";
};

export default function BrandLogo({ placement }: BrandLogoProps) {
  return (
    <span className={`brand-lockup brand-lockup-${placement}`}>
      <span className="brand-image">
        <Image
          src="/assets/whorizental.jpg"
          alt=""
          fill
          priority={placement === "header"}
          sizes={placement === "header" ? "165px" : "190px"}
        />
      </span>
      <span className="brand-tagline">Gaule ko Soch, Hacker ko Approach.</span>
    </span>
  );
}
