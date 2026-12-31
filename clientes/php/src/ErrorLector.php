<?php

declare(strict_types=1);

namespace LectorDni;

final class ErrorLector extends \RuntimeException
{
    public function __construct(string $mensaje, public readonly int $estado)
    {
        parent::__construct($mensaje, $estado);
    }
}
