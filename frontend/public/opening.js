{
  const opening = document.getElementById('opening')
  try {
    if (sessionStorage.getItem('casc-opened')) opening.remove()
    else sessionStorage.setItem('casc-opened', '1')
  } catch {
    // Storage can be disabled in private browsing.
  }
  opening.hidden = false
}
