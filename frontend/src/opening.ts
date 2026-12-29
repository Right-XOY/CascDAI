// The route already accepts input. Only the decorative layer moves during the handoff.
export function finishOpening() {
  const opening = document.getElementById('opening')
  if (!opening) return
  const remove = () => opening.remove()
  if (!opening.animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    remove()
    return
  }

  const mark = document.getElementById('opening-mark')!
  const logo = document.querySelector<HTMLImageElement>('#app .brand img')
  const to = logo?.getBoundingClientRect()
  let exit: Animation
  if (logo && to?.width && to.right > 0 && getComputedStyle(logo).visibility === 'visible') {
    const from = mark.getBoundingClientRect()
    const x = to.left + to.width / 2 - (from.left + from.width / 2)
    const y = to.top + to.height / 2 - (from.top + from.height / 2)
    opening.classList.add('landing')
    exit = mark.animate(
      [
        { transform: 'none' },
        { transform: `translate(${x}px, ${y}px) scale(${to.width / from.width})` },
      ],
      { duration: 400, easing: 'ease-in-out', fill: 'forwards' },
    )
  } else {
    // The workspace logo lives in a closed drawer on small screens.
    exit = opening.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 200, easing: 'ease-out' })
  }
  exit.finished.then(remove, remove)
}
