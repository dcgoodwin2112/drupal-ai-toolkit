<?php

declare(strict_types=1);

namespace Drupal\Tests\evalgate\Unit;

use Drupal\Core\DependencyInjection\ContainerBuilder;
use Drupal\Core\Routing\UrlGeneratorInterface;
use Drupal\Core\Utility\UnroutedUrlAssemblerInterface;
use Drupal\evalgate\ChallengeBuilder;
use Drupal\evalgate\EventSubscriber\ChallengeSubscriber;
use Drupal\Tests\UnitTestCase;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Event\ResponseEvent;
use Symfony\Component\HttpKernel\HttpKernelInterface;

/**
 * @coversDefaultClass \Drupal\evalgate\EventSubscriber\ChallengeSubscriber
 * @group evalgate
 */
final class ChallengeSubscriberTest extends UnitTestCase {

  protected function setUp(): void {
    parent::setUp();
    $address = 'http://localhost/.well-known/oauth-protected-resource';
    $generator = $this->createMock(UrlGeneratorInterface::class);
    $generator->method('generateFromRoute')->willReturn($address);
    $assembler = $this->createMock(UnroutedUrlAssemblerInterface::class);
    $assembler->method('assemble')->willReturn($address);
    $container = new ContainerBuilder();
    $container->set('url_generator', $generator);
    $container->set('unrouted_url_assembler', $assembler);
    \Drupal::setContainer($container);
  }

  public function testForbiddenResponseCarriesChallenge(): void {
    $request = Request::create('/api/drafts');
    $request->attributes->set('_evalgate_token_scopes', ['catalog.read']);
    $request->attributes->set('_evalgate_required_scope', 'catalog.drafts');
    $builder = new ChallengeBuilder();
    $event = new ResponseEvent($this->createMock(HttpKernelInterface::class), $request, HttpKernelInterface::MAIN_REQUEST, new Response('', 403));
    (new ChallengeSubscriber($builder))->onResponse($event);
    $value = $event->getResponse()->headers->get('WWW-Authenticate');
    $this->assertStringContainsString('scope="catalog.drafts catalog.read"', $value);
    $this->assertStringContainsString('resource_metadata="http://localhost/.well-known/oauth-protected-resource"', $value);
  }

}
