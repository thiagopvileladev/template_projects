document.addEventListener('click', function (evento) {
    var alvo = evento.target.closest('[data-confirmar]');
    if (alvo && !window.confirm(alvo.getAttribute('data-confirmar'))) {
        evento.preventDefault();
    }
});
