<?php

/**
 * @file
 * Runs one revision of evalgate for every request in the matrix and prints the responses.
 *
 * Usage: record.php <vendor/autoload.php> <module directory>
 */

declare(strict_types=1);

namespace Drupal\Core {

  /**
   * Stands in for URL generation: a route URL gets the prefix of the current language, a base: URI does not.
   */
  final class Url {
    public static string $prefix = '';

    private function __construct(private readonly string $url) {}

    public static function fromRoute(string $route, array $parameters = [], array $options = []): self {
      return new self('{origin}' . self::$prefix . '/.well-known/oauth-protected-resource');
    }

    public static function fromUri(string $uri, array $options = []): self {
      return new self('{origin}' . substr($uri, strlen('base:')));
    }

    public function toString(): string {
      return $this->url;
    }

  }
}

namespace {

  use Drupal\Core\Url;
  use Drupal\evalgate\Access\ScopeAccess;
  use Drupal\evalgate\ChallengeBuilder;
  use Drupal\evalgate\Controller\CatalogController;
  use Drupal\evalgate\EventSubscriber\ChallengeSubscriber;
  use Symfony\Component\HttpFoundation\JsonResponse;
  use Symfony\Component\HttpFoundation\Request;
  use Symfony\Component\HttpFoundation\Response;
  use Symfony\Component\HttpKernel\Event\ResponseEvent;
  use Symfony\Component\HttpKernel\HttpKernelInterface;
  use Symfony\Component\Routing\Route;

  require $argv[1];
  $module = $argv[2];
  spl_autoload_register(function (string $class) use ($module): void {
    if (str_starts_with($class, 'Drupal\\evalgate\\') && is_file($file = $module . '/src/' . strtr(substr($class, 16), '\\', '/') . '.php')) {
      require $file;
    }
  });
  $kernel = new class implements HttpKernelInterface {

    public function handle(Request $request, int $type = self::MAIN_REQUEST, bool $catch = TRUE): Response {
      throw new \LogicException();
    }

  };
  $routes = \Symfony\Component\Yaml\Yaml::parseFile($module . '/evalgate.routing.yml');
  $tokens = ['none' => NULL, '' => [], 'catalog.read' => ['catalog.read'], 'catalog.drafts' => ['catalog.drafts'], 'catalog.drafts catalog.read' => ['catalog.drafts', 'catalog.read']];
  $out = [];
  foreach (['', '/fr', '/de'] as $prefix) {
    Url::$prefix = $prefix;
    foreach ($routes as $route) {
      foreach ($tokens as $name => $scopes) {
        $request = Request::create($prefix . $route['path']);
        $request->attributes->set('_evalgate_token_scopes', $scopes);
        $required = $route['requirements']['_evalgate_scope'] ?? NULL;
        $request->attributes->set('_evalgate_required_scope', $required);
        $definition = new Route($route['path'], $route['defaults'], $route['requirements']);
        $status = match (TRUE) {
          $required === NULL => 200,
          $scopes === NULL => 401,
          default => (new ScopeAccess())->access($definition, $request)->isAllowed() ? 200 : 403,
        };
        [, $method] = explode('::', $route['defaults']['_controller']);
        $response = $status === 200 ? (new CatalogController())->$method() : new JsonResponse(['message' => $status === 401 ? 'Unauthorized' : 'Forbidden'], $status);
        if ($status === 401) {
          $response->headers->set('WWW-Authenticate', 'Bearer');
        }
        if (class_exists(ChallengeSubscriber::class)) {
          (new ChallengeSubscriber(new ChallengeBuilder()))->onResponse(new ResponseEvent($kernel, $request, HttpKernelInterface::MAIN_REQUEST, $response));
        }
        $out[$prefix . $route['path']][$name] = array_filter([
          'status' => $response->getStatusCode(),
          'challenge' => $response->headers->get('WWW-Authenticate'),
          'body' => json_decode($response->getContent(), TRUE),
        ], static fn ($v) => $v !== NULL);
      }
    }
  }
  print json_encode($out, JSON_UNESCAPED_SLASHES);
}
