const printButton = document.querySelector('header button');
printButton.hidden = false;
printButton.addEventListener('click', () => window.print());
