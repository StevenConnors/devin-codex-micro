// clang -Wall -Werror -fobjc-arc -framework Foundation tests/composer.m -o /tmp/composer-test
#import <Foundation/Foundation.h>
#include <assert.h>

static id attr(id node, NSString *name) { return [node objectForKey:name]; }
static BOOL visibleButton(id app, id target) { return ![attr(target, @"hidden") boolValue]; }
#define COMPOSER_TEST
#include "../extension/composer.m"

static id group(NSString *name, NSArray *children) {
    return @{@"AXRole": @"AXGroup", @"AXDOMClassList": @[name], @"AXChildren": children};
}
static id web(NSArray *children) {
    return @{@"AXRole": @"AXWebArea", @"AXChildren": children};
}
static id composer(NSArray *children) { return group(@"group/beard-band", children); }
static id button(NSString *label) {
    return @{@"AXRole": @"AXButton", @"AXDescription": label, @"AXEnabled": @(YES)};
}
static void expect(NSArray *children, NSString *expected, id button) {
    NSMutableArray *matches = [NSMutableArray array];
    id target = nil;
    NSString *result = nil;
    if (findComposers(web(children), NO, matches, 0))
        result = enterAction(nil, matches.firstObject, &target);
    assert(result == expected || [result isEqual:expected]);
    assert(target == button);
}

int main(void) {
    @autoreleasepool {
        id edit = button(@"Stop and edit"), send = button(@"Stop and send");
        id alt = @{@"AXRole": @"AXButton", @"AXTitle": @"Send voice message", @"AXEnabled": @(YES)};
        id recording = composer(@[group(@"buttons", @[edit, send])]);
        id idle = composer(@[button(@"Record voice prompt"), button(@"Send")]);
        expect(@[recording], @"Stop and send", send);
        expect(@[composer(@[alt, edit])], @"Send voice message", alt);
        NSMutableDictionary *both = [send mutableCopy];
        [both setObject:@"Send voice message" forKey:@"AXTitle"];
        expect(@[composer(@[edit, both])], @"Stop and send", both);
        expect(@[idle], @"Enter", nil);
        expect(@[group(@"terminal", @[])], @"Enter", nil);
        expect(@[web(@[recording]), group(@"@container/chat-history-container", @[recording]),
                 group(@"group/sidebar", @[recording]), idle], @"Enter", nil);
        expect(@[recording, idle], nil, nil);
        expect(@[composer(@[edit]), composer(@[send])], nil, nil);
        expect(@[composer(@[edit])], nil, nil);
        expect(@[composer(@[send])], nil, nil);
        expect(@[composer(@[edit, button(@"Send")])], nil, nil);
        expect(@[composer(@[edit, send, alt])], nil, nil);
        expect(@[composer(@[edit, send, button(@"Stop and send")])], nil, nil);
        expect(@[composer(@[edit, send, button(@"Record voice prompt")])], nil, nil);
        expect(@[composer(@[edit, send, button(@"Processing…")])], nil, nil);
        expect(@[composer(@[button(@"Send"), @{@"AXRole": @"AXStaticText", @"AXValue": @"Processing..."}])], nil, nil);
        expect(@[composer(@[edit, web(@[send])])], nil, nil);
        expect(@[composer(@[button(@"Unknown")])], nil, nil);
        expect(@[recording, @{}], nil, nil);
        for (id control in @[edit, send]) {
            NSMutableDictionary *changed = [control mutableCopy];
            id other = control == edit ? send : edit;
            [changed setObject:@(NO) forKey:@"AXEnabled"];
            expect(@[composer(@[other, changed])], nil, nil);
            [changed setObject:@(YES) forKey:@"AXEnabled"];
            [changed setObject:@(YES) forKey:@"hidden"];
            expect(@[composer(@[other, changed])], nil, nil);
        }
        puts("Composer Enter matcher passed");
    }
}
