<?php

declare(strict_types=1);

namespace LectorDni;

final class ErrorLector extends \RuntimeException
{
    /** @param string $codigo código estable: token_invalido, sin_fotos, ocupado… */
    public function __construct(string $mensaje, public readonly int $estado, public readonly string $codigo = '')
    {
        parent::__construct($mensaje, $estado);
    }
}
