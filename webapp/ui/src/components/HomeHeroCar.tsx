export interface HomeHeroCarProps {
  /** Optional future 3D model URL (.glb); unused while displaying the static studio cutout. */
  modelSrc?: string
}

// Static transparent cutout render with a single soft dark contact shadow.
export function HomeHeroCar(_props: HomeHeroCarProps) {
  return (
    <div className="home-car-stage" data-hero-car="cutout">
      <div className="car-contact-shadow" aria-hidden="true" />
      <picture className="car-render-wrap">
        <source srcSet="/images/car.avif" type="image/avif" />
        <source srcSet="/images/car.webp" type="image/webp" />
        <img
          src="/images/car.png"
          width={600}
          height={338}
          alt="Open-wheel race car render"
          className="car-render-img"
          decoding="async"
        />
      </picture>
    </div>
  )
}
