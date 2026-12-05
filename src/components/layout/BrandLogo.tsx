type BrandLogoProps = {
  placement: "header" | "footer";
};

export default function BrandLogo({ placement }: BrandLogoProps) {
  return (
    <span className={`brand-lockup brand-lockup-${placement}`}>
      <span className="brand-mark" aria-hidden="true">TG</span>
      <span className="brand-name">Tech<span>Gaule</span></span>
      {placement === "footer" ? (
        <span className="brand-tagline">Gaule ko Soch, Hacker ko Approach.</span>
      ) : null}
    </span>
  );
}
